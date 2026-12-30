from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from enum import Enum

from .eras import Era, era_for_set
from .item_enums import Language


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
class SetPurchases:
    year: int
    set_name: str
    language: Language
    amount: int


@dataclass(frozen=True)
class YearlyEraPurchases:
    years: list[int]
    by_era: dict[Era | None, list[int]]


def build_yearly_era_purchases(set_purchases: Sequence[SetPurchases]) -> YearlyEraPurchases:
    """
    Totals per era for every year from the first purchase to the last. Every era is included, and
    purchases without one are under None.
    """
    totals: Counter[tuple[Era | None, int]] = Counter()
    for p in set_purchases:
        totals[era_for_set(p.set_name, p.language), p.year] += p.amount

    purchase_years = [p.year for p in set_purchases]
    years = list(range(min(purchase_years), max(purchase_years) + 1)) if purchase_years else []
    eras: list[Era | None] = [*Era, None]
    return YearlyEraPurchases(
        years=years,
        by_era={era: [totals[era, year] for year in years] for era in eras},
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
    """Eras without any sold items are left out"""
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
