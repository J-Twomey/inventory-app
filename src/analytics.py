from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from enum import Enum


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
