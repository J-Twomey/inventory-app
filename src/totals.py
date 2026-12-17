from collections.abc import Sequence
from dataclasses import dataclass

from .item_enums import SaleCurrency
from .models import (
    Item,
    Submission,
)


@dataclass(frozen=True)
class ItemTotals:
    purchase_price: int
    grading_fees: int
    total_cost: int
    return_jpy: int
    net_jpy: int
    sold_cost: int
    sale_total_usd: float

    @property
    def net_percent(self) -> float | None:
        if self.sold_cost == 0:
            return None
        return round(100 * self.net_jpy / self.sold_cost, 2)


def sum_item_totals(items: Sequence[Item]) -> ItemTotals:
    sold = [item for item in items if item.net_jpy is not None]
    return ItemTotals(
        purchase_price=sum(item.purchase_price_for_totals for item in items),
        grading_fees=sum(item.total_grading_fees for item in items),
        total_cost=sum(item.total_cost_for_totals for item in items),
        return_jpy=sum(item.return_jpy or 0 for item in sold),
        net_jpy=sum(item.net_jpy or 0 for item in sold),
        sold_cost=sum(item.total_cost for item in sold),
        sale_total_usd=round(
            sum(item.sale_total or 0 for item in items if item.sale_currency == SaleCurrency.USD),
            2,
        ),
    )


@dataclass(frozen=True)
class SubmissionTotals:
    grading_cost: int
    total_return: int
    total_profit: int
    profit_on_sold: int
    num_sold: int
    num_closed: int

    @property
    def profit_per_sold(self) -> int | None:
        if self.num_sold == 0:
            return None
        return round(self.profit_on_sold / self.num_sold)

    @property
    def profit_per_closed(self) -> int | None:
        if self.num_closed == 0:
            return None
        return round(self.profit_on_sold / self.num_closed)


def sum_submission_totals(submissions: Sequence[Submission]) -> SubmissionTotals:
    return SubmissionTotals(
        grading_cost=sum(s.grading_cost for s in submissions),
        total_return=sum(s.total_return for s in submissions),
        total_profit=sum(s.total_profit for s in submissions),
        profit_on_sold=sum(s.profit_on_sold for s in submissions),
        num_sold=sum(s.num_sold for s in submissions),
        num_closed=sum(s.num_closed for s in submissions),
    )
