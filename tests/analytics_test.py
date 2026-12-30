from datetime import date

import pytest

from src.analytics import (
    EraProfit,
    Period,
    PeriodTotals,
    SalesTotals,
    SetProfits,
    SetPurchases,
    build_era_profits,
    build_period_totals,
    build_yearly_era_purchases,
)
from src.eras import Era
from src.item_enums import Language


@pytest.mark.parametrize(
    ('period', 'day', 'expected'),
    [
        pytest.param(Period.YEAR, date(2026, 12, 31), '2026', id='year'),
        pytest.param(Period.QUARTER, date(2026, 1, 1), 'Q1 2026', id='q1_start'),
        pytest.param(Period.QUARTER, date(2026, 3, 31), 'Q1 2026', id='q1_end'),
        pytest.param(Period.QUARTER, date(2026, 4, 1), 'Q2 2026', id='q2_start'),
        pytest.param(Period.QUARTER, date(2026, 9, 30), 'Q3 2026', id='q3_end'),
        pytest.param(Period.QUARTER, date(2026, 12, 31), 'Q4 2026', id='q4_end'),
        pytest.param(Period.MONTH, date(2026, 1, 31), 'Jan 2026', id='january'),
        pytest.param(Period.MONTH, date(2026, 12, 1), 'Dec 2026', id='december'),
    ],
)
def test_period_label_for_day(period: Period, day: date, expected: str) -> None:
    assert period.label_at(period.index_of(day)) == expected


@pytest.mark.parametrize(
    ('period', 'expected'),
    [
        pytest.param(
            Period.YEAR,
            [PeriodTotals('2025', 100, 0, 0, 0, 0), PeriodTotals('2026', 50, 900, 300, 10, 0)],
            id='year',
        ),
        pytest.param(
            Period.QUARTER,
            [
                PeriodTotals('Q4 2025', 100, 0, 0, 0, 0),
                PeriodTotals('Q1 2026', 50, 500, 200, 0, 0),
                PeriodTotals('Q2 2026', 0, 400, 100, 10, 0),
            ],
            id='quarter',
        ),
        pytest.param(
            Period.MONTH,
            [
                PeriodTotals('Dec 2025', 100, 0, 0, 0, 0),
                PeriodTotals('Jan 2026', 20, 0, 0, 0, 0),
                PeriodTotals('Feb 2026', 0, 0, 0, 0, 0),
                PeriodTotals('Mar 2026', 30, 500, 200, 0, 0),
                PeriodTotals('Apr 2026', 0, 400, 100, 10, 0),
            ],
            id='month',
        ),
    ],
)
def test_build_period_totals_groups_months(period: Period, expected: list[PeriodTotals]) -> None:
    purchases = {date(2025, 12, 1): 100, date(2026, 1, 1): 20, date(2026, 3, 1): 30}
    sales = {date(2026, 3, 1): SalesTotals(500, 200), date(2026, 4, 1): SalesTotals(400, 100)}
    fees = {date(2026, 4, 1): 10}

    totals = build_period_totals(purchases, sales, fees, {}, period, 12, date(2026, 4, 15))

    assert totals == expected


def test_build_period_totals_limits_to_newest_columns() -> None:
    purchases = {date(2020, 1, 1): 100}

    totals = build_period_totals(purchases, {}, {}, {}, Period.MONTH, 3, date(2026, 1, 15))

    assert [t.label for t in totals] == ['Nov 2025', 'Dec 2025', 'Jan 2026']


def test_build_period_totals_excludes_periods_after_today() -> None:
    purchases = {date(2026, 1, 1): 100, date(2026, 2, 1): 50}

    totals = build_period_totals(purchases, {}, {}, {}, Period.MONTH, 12, date(2026, 1, 15))

    assert totals == [PeriodTotals('Jan 2026', 100, 0, 0, 0, 0)]


def test_build_period_totals_sums_misc_by_period() -> None:
    misc = {date(2025, 12, 1): 100, date(2026, 1, 1): 50, date(2026, 2, 1): -80}

    totals = build_period_totals({}, {}, {}, misc, Period.YEAR, 12, date(2026, 2, 15))

    assert totals == [
        PeriodTotals('2025', 0, 0, 0, 0, 100),
        PeriodTotals('2026', 0, 0, 0, 0, -30),
    ]


def test_build_period_totals_no_data_shows_current_period() -> None:
    totals = build_period_totals({}, {}, {}, {}, Period.YEAR, 12, date(2026, 1, 15))

    assert totals == [PeriodTotals('2026', 0, 0, 0, 0, 0)]


def test_period_totals_profit_loss_is_sales_minus_purchases() -> None:
    assert PeriodTotals('2026', 700, 500, 200, 0, 0).profit_loss == -200


def test_period_totals_profit_loss_after_fees_subtracts_grading_fees() -> None:
    assert PeriodTotals('2026', 700, 500, 200, 50, 0).profit_loss_after_fees == -250


def test_build_yearly_era_purchases_sums_sets_of_the_same_era() -> None:
    totals = build_yearly_era_purchases(
        [
            SetPurchases(2026, 'Base Set', Language.JAPANESE, 100),
            SetPurchases(2026, 'Jungle', Language.JAPANESE, 20),
        ],
    )
    assert totals.by_era[Era.OLD_BACK] == [120]


def test_build_yearly_era_purchases_puts_unmapped_sets_under_none() -> None:
    totals = build_yearly_era_purchases(
        [SetPurchases(2026, 'Not A Set', Language.JAPANESE, 100)],
    )
    assert totals.by_era[None] == [100]


def test_build_yearly_era_purchases_includes_years_without_purchases() -> None:
    totals = build_yearly_era_purchases(
        [
            SetPurchases(2024, 'Base Set', Language.JAPANESE, 100),
            SetPurchases(2026, 'Base Set', Language.JAPANESE, 20),
        ],
    )
    assert totals.years == [2024, 2025, 2026]
    assert totals.by_era[Era.OLD_BACK] == [100, 0, 20]


def test_build_yearly_era_purchases_without_purchases() -> None:
    totals = build_yearly_era_purchases([])
    assert totals.years == []
    assert totals.by_era == {era: [] for era in [*Era, None]}


def test_build_era_profits_weights_percent_by_total_cost() -> None:
    profits = build_era_profits(
        [
            SetProfits('Base Set', Language.JAPANESE, net_jpy=2000, total_cost=1000, num_sold=1),
            SetProfits('Jungle', Language.JAPANESE, net_jpy=0, total_cost=3000, num_sold=2),
        ],
    )
    assert profits == [EraProfit(Era.OLD_BACK, net_jpy=2000, total_cost=4000, num_sold=3)]
    assert profits[0].percent == 50


def test_build_era_profits_orders_eras_with_none_last() -> None:
    profits = build_era_profits(
        [
            SetProfits('Not A Set', Language.JAPANESE, net_jpy=1, total_cost=1, num_sold=1),
            SetProfits('sv9', Language.JAPANESE, net_jpy=1, total_cost=1, num_sold=1),
            SetProfits('Base Set', Language.JAPANESE, net_jpy=1, total_cost=1, num_sold=1),
        ],
    )
    assert [p.era for p in profits] == [Era.OLD_BACK, Era.MODERN, None]


def test_era_profit_percent_without_cost() -> None:
    assert EraProfit(Era.MODERN, net_jpy=100, total_cost=0, num_sold=1).percent == 0
