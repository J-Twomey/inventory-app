import pytest

from src import item_enums


@pytest.mark.parametrize(
    ('platform', 'expected_currency'),
    [
        pytest.param(item_enums.SellingPlatform.EBAY, item_enums.SaleCurrency.USD, id='ebay'),
        pytest.param(
            item_enums.SellingPlatform.FANATICS,
            item_enums.SaleCurrency.USD,
            id='fanatics',
        ),
        pytest.param(
            item_enums.SellingPlatform.MERCARI,
            item_enums.SaleCurrency.JPY,
            id='mercari',
        ),
        pytest.param(
            item_enums.SellingPlatform.CONSIGNMENT,
            item_enums.SaleCurrency.USD,
            id='consignment',
        ),
        pytest.param(item_enums.SellingPlatform.SHOP, item_enums.SaleCurrency.JPY, id='shop'),
        pytest.param(
            item_enums.SellingPlatform.OTHER_USD,
            item_enums.SaleCurrency.USD,
            id='other_usd',
        ),
        pytest.param(
            item_enums.SellingPlatform.OTHER_JPY,
            item_enums.SaleCurrency.JPY,
            id='other_jpy',
        ),
    ],
)
def test_selling_platform_sale_currency(
    platform: item_enums.SellingPlatform,
    expected_currency: item_enums.SaleCurrency,
) -> None:
    assert platform.sale_currency == expected_currency


def test_selling_platform_sale_currency_covers_every_platform() -> None:
    assert {p.sale_currency for p in item_enums.SellingPlatform} == set(item_enums.SaleCurrency)
