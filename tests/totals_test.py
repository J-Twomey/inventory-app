import pytest

from src import item_enums
from src.models import Submission
from src.totals import (
    ItemTotals,
    SubmissionTotals,
    sum_item_totals,
    sum_submission_totals,
)

from .conftest import ItemFactory


@pytest.mark.parametrize(
    ('selling_platform', 'expected'),
    [
        pytest.param(item_enums.SellingPlatform.EBAY, 150.5, id='usd_platform'),
        pytest.param(item_enums.SellingPlatform.MERCARI, 0.0, id='jpy_platform_excluded'),
    ],
)
def test_sum_item_totals_sale_total_usd(
    item_factory: ItemFactory,
    selling_platform: item_enums.SellingPlatform,
    expected: float,
) -> None:
    item = item_factory.get(selling_platform=selling_platform, sale_total=150.5)
    assert sum_item_totals([item]).sale_total_usd == expected


def test_sum_item_totals_purchase_price_excludes_from_group(item_factory: ItemFactory) -> None:
    items = [
        item_factory.get(idx=1, purchase_price=1000),
        item_factory.get(
            idx=2,
            purchase_price=200,
            object_variant=item_enums.ObjectVariant.GROUP_PURCHASE,
        ),
        item_factory.get(
            idx=3,
            purchase_price=30,
            object_variant=item_enums.ObjectVariant.FROM_GROUP,
        ),
    ]
    assert sum_item_totals(items).purchase_price == 1200


def test_sum_item_totals_total_cost_excludes_from_group_purchase_price(
    item_factory: ItemFactory,
) -> None:
    items = [
        item_factory.get(idx=1, purchase_price=1000, import_fee=100),
        item_factory.get(
            idx=2,
            purchase_price=30,
            import_fee=5,
            object_variant=item_enums.ObjectVariant.FROM_GROUP,
        ),
    ]
    assert sum_item_totals(items).total_cost == 1105


def test_sum_item_totals_no_items() -> None:
    assert sum_item_totals([]) == ItemTotals(0, 0, 0, 0, 0, 0, 0.0)


@pytest.mark.parametrize(
    ('net_jpy', 'sold_cost', 'expected'),
    [
        pytest.param(10000, 2000, 500.0, id='gain'),
        pytest.param(-500, 2000, -25.0, id='loss'),
        pytest.param(1, 3, 33.33, id='rounds_to_two_decimals'),
        pytest.param(0, 0, None, id='nothing_sold'),
    ],
)
def test_item_totals_net_percent(net_jpy: int, sold_cost: int, expected: float | None) -> None:
    totals = ItemTotals(0, 0, 0, 0, net_jpy, sold_cost, 0.0)
    assert totals.net_percent == expected


def test_sum_submission_totals(submissions_for_totals: list[Submission]) -> None:
    assert sum_submission_totals(submissions_for_totals) == SubmissionTotals(
        grading_cost=3000,
        total_return=4800,
        total_profit=-2200,
        profit_on_sold=2800,
        num_sold=1,
        num_closed=1,
    )


def test_sum_submission_totals_no_submissions() -> None:
    assert sum_submission_totals([]) == SubmissionTotals(0, 0, 0, 0, 0, 0)


@pytest.mark.parametrize(
    ('profit_on_sold', 'num_sold', 'num_closed', 'expected_per_sold', 'expected_per_closed'),
    [
        pytest.param(1000, 3, 4, 333, 250, id='weighted_by_cards_sold_and_closed'),
        pytest.param(-900, 2, 3, -450, -300, id='loss'),
        pytest.param(0, 0, 2, None, 0, id='nothing_sold'),
        pytest.param(0, 0, 0, None, None, id='nothing_closed'),
    ],
)
def test_submission_totals_profit_per_sold_and_closed(
    profit_on_sold: int,
    num_sold: int,
    num_closed: int,
    expected_per_sold: int | None,
    expected_per_closed: int | None,
) -> None:
    totals = SubmissionTotals(0, 0, 0, profit_on_sold, num_sold, num_closed)
    assert totals.profit_per_sold == expected_per_sold
    assert totals.profit_per_closed == expected_per_closed
