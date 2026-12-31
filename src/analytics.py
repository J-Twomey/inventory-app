from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from enum import Enum

from .eras import Era, era_for_set
from .item_enums import Language, ObjectVariant, Route, Status


class Period(Enum):
    YEAR = 'year'
    QUARTER = 'quarter'
    MONTH = 'month'

    @property
    def num_months(self) -> int:
        mapping = {
            Period.YEAR: 12,
            Period.QUARTER: 3,
            Period.MONTH: 1,
        }
        return mapping[self]

    def index_of(self, day: date) -> int:
        """Position of the period containing day, counting periods from year 0"""
        return (day.year * 12 + day.month - 1) // self.num_months

    def label_at(self, index: int) -> str:
        year, month = divmod(index * self.num_months, 12)
        if self == Period.YEAR:
            return str(year)
        if self == Period.QUARTER:
            return f'Q{month // 3 + 1} {year}'
        return date(year, month + 1, 1).strftime('%b %Y')


@dataclass(frozen=True)
class SalesTotals:
    return_jpy: int
    net_jpy: int


@dataclass(frozen=True)
class PeriodTotals:
    label: str
    purchases: int
    sales: int
    profit_on_sales: int
    grading_fees: int
    misc: int

    @property
    def profit_loss(self) -> int:
        return self.sales - self.purchases

    @property
    def profit_loss_after_fees(self) -> int:
        return self.profit_loss - self.grading_fees


def build_period_totals(
    monthly_purchases: Mapping[date, int],
    monthly_sales: Mapping[date, SalesTotals],
    monthly_grading_fees: Mapping[date, int],
    monthly_misc: Mapping[date, int],
    period: Period,
    num_columns: int,
    today: date,
) -> list[PeriodTotals]:
    """
    Totals for the num_columns periods ending with today's, oldest first. Periods before the
    first purchase, sale, grading fee or misc. amount are left out, so there can be fewer than
    num_columns.
    """
    last = period.index_of(today)
    first_with_data = min(
        (
            period.index_of(month)
            for month in [
                *monthly_purchases,
                *monthly_sales,
                *monthly_grading_fees,
                *monthly_misc,
            ]
        ),
        default=last,
    )
    first = max(last - num_columns + 1, min(first_with_data, last))

    def sum_months(monthly_amounts: Mapping[date, int], index: int) -> int:
        return sum(
            amount for month, amount in monthly_amounts.items() if period.index_of(month) == index
        )

    totals = []
    for index in range(first, last + 1):
        sales = [s for month, s in monthly_sales.items() if period.index_of(month) == index]
        totals.append(
            PeriodTotals(
                label=period.label_at(index),
                purchases=sum_months(monthly_purchases, index),
                sales=sum(s.return_jpy for s in sales),
                profit_on_sales=sum(s.net_jpy for s in sales),
                grading_fees=sum_months(monthly_grading_fees, index),
                misc=sum_months(monthly_misc, index),
            ),
        )
    return totals


@dataclass(frozen=True)
class GroupTotals:
    count: int = 0
    amount: int = 0

    def __add__(self, other: 'GroupTotals') -> 'GroupTotals':
        return GroupTotals(self.count + other.count, self.amount + other.amount)


@dataclass(frozen=True)
class ItemGroup:
    """
    Items that share a year, set and language, with their number and total yen. Subclasses decide
    what the year and amount are, and add any other fields the items share.
    """

    year: int
    set_name: str
    language: Language
    count: int
    amount: int

    @property
    def era(self) -> Era | None:
        return era_for_set(self.set_name, self.language)

    @property
    def totals(self) -> GroupTotals:
        return GroupTotals(self.count, self.amount)


@dataclass(frozen=True)
class YearlyEraAmounts:
    years: list[int]
    by_era: dict[Era | None, list[int]]


def build_yearly_era_amounts(groups: Sequence[ItemGroup]) -> YearlyEraAmounts:
    """
    Amounts per era for every year from the first group to the last. Every era is included, and
    groups without one are under None.
    """
    amounts: Counter[tuple[Era | None, int]] = Counter()
    for g in groups:
        amounts[g.era, g.year] += g.amount

    group_years = [g.year for g in groups]
    years = list(range(min(group_years), max(group_years) + 1)) if group_years else []
    eras: list[Era | None] = [*Era, None]
    return YearlyEraAmounts(
        years=years,
        by_era={era: [amounts[era, year] for year in years] for era in eras},
    )


@dataclass(frozen=True)
class SetProfits:
    set_name: str
    language: Language
    net_jpy: int
    total_cost: int
    num_sold: int


@dataclass(frozen=True)
class EraProfit:
    era: Era | None
    net_jpy: int
    total_cost: int
    num_sold: int

    @property
    def percent(self) -> float:
        """Average net percent of the sold items, weighted by their total cost"""
        if self.total_cost == 0:
            return 0.0
        return round(100 * self.net_jpy / self.total_cost, 2)


def build_era_profits(set_profits: Sequence[SetProfits]) -> list[EraProfit]:
    by_era: dict[Era | None, list[SetProfits]] = {}
    for p in set_profits:
        by_era.setdefault(era_for_set(p.set_name, p.language), []).append(p)

    return [
        EraProfit(
            era=era,
            net_jpy=sum(p.net_jpy for p in by_era[era]),
            total_cost=sum(p.total_cost for p in by_era[era]),
            num_sold=sum(p.num_sold for p in by_era[era]),
        )
        for era in [*Era, None]
        if era in by_era
    ]


@dataclass(frozen=True)
class PurchaseGroup(ItemGroup):
    status: Status
    object_variant: ObjectVariant
    route: Route


@dataclass(frozen=True)
class PurchaseBreakdowns:
    by_year: dict[int, GroupTotals]
    by_era: dict[Era | None, GroupTotals]
    by_status: dict[Status, GroupTotals]
    by_route: dict[Route, GroupTotals]


def build_purchase_breakdowns(groups: Sequence[PurchaseGroup]) -> PurchaseBreakdowns:
    """
    A group purchase counts as one purchase in its year. Eras, statuses and routes only
    include items bought individually, so they leave out both group purchases and the items that
    came from them.

    Years, statuses and routes without any purchases are included, but eras aren't.
    """
    by_year: defaultdict[int, GroupTotals] = defaultdict(GroupTotals)
    by_era: defaultdict[Era | None, GroupTotals] = defaultdict(GroupTotals)
    by_status: defaultdict[Status, GroupTotals] = defaultdict(GroupTotals)
    by_route: defaultdict[Route, GroupTotals] = defaultdict(GroupTotals)
    for g in groups:
        if g.object_variant == ObjectVariant.FROM_GROUP:
            continue
        by_year[g.year] += g.totals
        if g.object_variant == ObjectVariant.STANDARD:
            by_era[g.era] += g.totals
            by_status[g.status] += g.totals
            by_route[g.route] += g.totals

    years = range(min(by_year), max(by_year) + 1) if by_year else []
    return PurchaseBreakdowns(
        by_year={year: by_year[year] for year in years},
        by_era={era: by_era[era] for era in [*Era, None] if era in by_era},
        by_status={status: by_status[status] for status in Status},
        by_route={route: by_route[route] for route in Route},
    )
