import pytest

from src import item_enums
from src.item_totals import (
    ItemTotals,
    sum_item_totals,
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
