from collections.abc import Callable
from datetime import date

import pytest
from sqlalchemy.orm import Session

from src import (
    crud,
    item_enums,
    models,
    schemas,
)
from src.analytics import PurchaseGroup, SalesTotals, SetProfits
from src.totals import ItemTotals

from .conftest import (
    ExpenseCreateFactory,
    ExpenseFactory,
    GradingRecordFactory,
    ItemCreateFactory,
    ItemFactory,
    RefundCreateFactory,
    RefundFactory,
    RemunerationCreateFactory,
    RemunerationFactory,
    SubmissionFactory,
    closed_item,
    column_values,
    purchase_grading,
)


def test_create_item_all_nullables_none(
    db_session: Session,
    item_create_factory: ItemCreateFactory,
) -> None:
    item = item_create_factory.get()
    db_item = crud.create_item(db_session, item)
    item_from_db = db_session.query(models.Item).first()
    assert db_item.id is not None
    assert db_item == item_from_db
    assert db_item.name == 'TESTER'


def test_create_item_all_nullables_provided(
    db_session: Session,
    item_create_factory: ItemCreateFactory,
) -> None:
    item = item_create_factory.get(
        qualifiers=[item_enums.Qualifier.UNLIMITED],
        status=item_enums.Status.CLOSED,
        selling_platform=item_enums.SellingPlatform.EBAY,
        details='Mint',
        purchase_grading_company=item_enums.GradingCompany.PSA,
        purchase_grade=10.0,
        purchase_cert=123456789,
        list_price=500.0,
        list_type=item_enums.ListingType.FIXED,
        list_date=date(2025, 10, 10),
        sale_total=550.0,
        sale_date=date(2025, 10, 11),
        shipping=25.0,
        sale_fee=25.0,
        jpy_exchange_rate=150.0,
    )
    db_item = crud.create_item(db_session, item)
    item_from_db = db_session.query(models.Item).first()
    assert db_item.id is not None
    assert db_item == item_from_db
    assert db_item.name == 'TESTER'
    assert db_item.sale_total == 550.0


def test_create_item_multiple_qualifiers(
    db_session: Session,
    item_create_factory: ItemCreateFactory,
) -> None:
    input_qualifiers = [item_enums.Qualifier.REVERSE_HOLO, item_enums.Qualifier.CRYSTAL]
    item = item_create_factory.get(
        qualifiers=input_qualifiers,
    )
    db_item = crud.create_item(db_session, item)
    item_from_db = db_session.query(models.Item).first()
    assert db_item.id is not None
    assert db_item == item_from_db
    assert db_item.qualifiers == input_qualifiers


def test_create_item_with_submitted_status_rejected(
    db_session: Session,
    item_create_factory: ItemCreateFactory,
) -> None:
    item = item_create_factory.get(
        status=item_enums.Status.SUBMITTED,
        intent=item_enums.Intent.GRADE,
    )
    with pytest.raises(
        ValueError,
        match='A new item cannot be created with a status of SUBMITTED',
    ):
        crud.create_item(db_session, item)

    assert db_session.query(models.Item).count() == 0


def test_get_item_returns_correct_item(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(name='GET_ITEM_TEST_ITEM')
    db_session.add(item)

    result = crud.get_item(db_session, item.id)
    assert result is not None
    assert result.id == item.id
    assert result.name == 'GET_ITEM_TEST_ITEM'


def test_get_item_no_item(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(name='GET_ITEM_TEST_NO_ITEM')
    db_session.add(item)
    db_session.flush()
    result = crud.get_item(db_session, item.id + 1)
    assert result is None


def test_search_for_items_limit_returns_newest_items(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    db_session.add_all([item_factory.get(idx=i) for i in range(1, 5)])
    db_session.flush()

    result = crud.search_for_items(db_session, schemas.ItemSearch(), limit=2)

    assert [r.id for r in result] == [4, 3]


def test_search_for_items_before_id_returns_only_older_items(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    db_session.add_all([item_factory.get(idx=i) for i in range(1, 5)])
    db_session.flush()

    result = crud.search_for_items(db_session, schemas.ItemSearch(), before_id=3)

    assert [r.id for r in result] == [2, 1]


def test_search_for_items_before_id_applies_search(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    db_session.add_all(
        [
            item_factory.get(idx=1, name='match'),
            item_factory.get(idx=2, name='other'),
            item_factory.get(idx=3, name='match'),
            item_factory.get(idx=4, name='match'),
        ],
    )
    db_session.flush()

    result = crud.search_for_items(
        db_session,
        schemas.ItemSearch(name='match'),
        before_id=4,
        limit=5,
    )

    assert [r.id for r in result] == [3, 1]


def test_count_items_no_search_counts_all_items(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    db_session.add_all([item_factory.get(idx=i) for i in range(1, 4)])
    db_session.flush()

    assert crud.count_items(db_session) == 3


def test_count_items_counts_only_matching_items(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    db_session.add_all(
        [
            item_factory.get(idx=1, qualifiers=[item_enums.Qualifier.FIRST_EDITION]),
            item_factory.get(idx=2, qualifiers=[]),
            item_factory.get(idx=3, qualifiers=[item_enums.Qualifier.FIRST_EDITION]),
        ],
    )
    db_session.flush()
    search_params = schemas.ItemSearch(qualifiers=[item_enums.Qualifier.FIRST_EDITION])

    assert crud.count_items(db_session, search_params) == 2


def test_count_items_no_items(db_session: Session) -> None:
    assert crud.count_items(db_session) == 0


@pytest.mark.usefixtures('items_for_totals')
def test_get_item_totals(
    db_session: Session,
) -> None:
    assert crud.get_item_totals(db_session) == ItemTotals(
        purchase_price=3000,
        grading_fees=3000,
        total_cost=6200,
        return_jpy=12000,
        net_jpy=10000,
        sold_cost=2000,
        sale_total_usd=100.0,
    )


def test_get_all_submissions(
    db_session: Session,
    submissions_for_totals: list[models.Submission],
) -> None:
    result = crud.get_all_submissions(db_session)
    assert {s.id for s in result} == {s.id for s in submissions_for_totals}


def test_get_item_totals_purchase_price_excludes_from_group(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    db_session.add_all(
        [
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
        ],
    )
    db_session.flush()

    assert crud.get_item_totals(db_session).purchase_price == 1200


def test_get_item_totals_total_cost_excludes_from_group_purchase_price(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    db_session.add_all(
        [
            item_factory.get(idx=1, purchase_price=1000, import_fee=100),
            item_factory.get(
                idx=2,
                purchase_price=30,
                import_fee=5,
                object_variant=item_enums.ObjectVariant.FROM_GROUP,
            ),
        ],
    )
    db_session.flush()

    assert crud.get_item_totals(db_session).total_cost == 1105


def test_get_monthly_purchases_sums_price_and_import_fee_by_month(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    db_session.add_all(
        [
            item_factory.get(1, purchase_date=date(2026, 1, 1), purchase_price=1000),
            item_factory.get(
                2,
                purchase_date=date(2026, 1, 31),
                purchase_price=200,
                import_fee=30,
            ),
            item_factory.get(3, purchase_date=date(2025, 1, 5), purchase_price=4),
        ],
    )
    db_session.flush()

    assert crud.get_monthly_purchases(db_session) == {
        date(2025, 1, 1): 4,
        date(2026, 1, 1): 1230,
    }


def test_get_monthly_purchases_excludes_from_group_purchase_price(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    db_session.add(
        item_factory.get(
            purchase_date=date(2026, 1, 1),
            purchase_price=1000,
            import_fee=5,
            object_variant=item_enums.ObjectVariant.FROM_GROUP,
        ),
    )
    db_session.flush()

    assert crud.get_monthly_purchases(db_session) == {date(2026, 1, 1): 5}


def test_get_purchase_groups_sums_matching_items(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    japanese, storage = item_enums.Language.JAPANESE, item_enums.Status.STORAGE
    db_session.add_all(
        [
            item_factory.get(
                idx,
                purchase_date=purchase_date,
                language=japanese,
                status=storage,
                purchase_price=1000,
                import_fee=15,
            )
            for idx, purchase_date in enumerate([date(2026, 1, 1), date(2026, 12, 31)], start=1)
        ],
    )
    db_session.flush()

    assert crud.get_purchase_groups(db_session) == [
        PurchaseGroup(
            2026,
            'Base Set',
            japanese,
            count=2,
            amount=2030,
            status=storage,
            object_variant=item_enums.ObjectVariant.STANDARD,
            route=item_enums.Route.RAW_SELL,
        ),
    ]


def test_get_purchase_groups_separates_years_sets_and_languages(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    japanese, english = item_enums.Language.JAPANESE, item_enums.Language.ENGLISH
    this_year, last_year = date(2026, 1, 1), date(2025, 12, 31)
    db_session.add_all(
        [
            item_factory.get(1, purchase_date=this_year, set_name='Base Set', language=japanese),
            item_factory.get(2, purchase_date=last_year, set_name='Base Set', language=japanese),
            item_factory.get(3, purchase_date=this_year, set_name='Jungle', language=japanese),
            item_factory.get(4, purchase_date=this_year, set_name='Base Set', language=english),
        ],
    )
    db_session.flush()

    groups = crud.get_purchase_groups(db_session)

    assert {(g.year, g.set_name, g.language) for g in groups} == {
        (2026, 'Base Set', japanese),
        (2025, 'Base Set', japanese),
        (2026, 'Jungle', japanese),
        (2026, 'Base Set', english),
    }


def test_get_purchase_groups_separates_object_variants(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    variants = item_enums.ObjectVariant
    db_session.add_all(
        [
            item_factory.get(1, object_variant=variants.STANDARD),
            item_factory.get(2, object_variant=variants.GROUP_PURCHASE),
            item_factory.get(3, object_variant=variants.FROM_GROUP),
            item_factory.get(4, object_variant=variants.FROM_GROUP),
        ],
    )
    db_session.flush()

    counts = {g.object_variant: g.count for g in crud.get_purchase_groups(db_session)}
    assert counts == {
        variants.STANDARD: 1,
        variants.GROUP_PURCHASE: 1,
        variants.FROM_GROUP: 2,
    }


def test_get_purchase_groups_excludes_from_group_purchase_price(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    db_session.add(
        item_factory.get(
            purchase_price=1000,
            import_fee=5,
            object_variant=item_enums.ObjectVariant.FROM_GROUP,
        ),
    )
    db_session.flush()

    assert [g.amount for g in crud.get_purchase_groups(db_session)] == [5]


def test_get_profits_by_set_leaves_out_unsold_items(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    sold = closed_item(item_factory)
    db_session.add_all([sold, item_factory.get(idx=2)])
    db_session.flush()

    assert crud.get_profits_by_set(db_session) == [
        SetProfits(sold.set_name, sold.language, net_jpy=329000, total_cost=1000, num_sold=1),
    ]


def test_get_monthly_sales_uses_sale_date(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    db_session.add_all([closed_item(item_factory), item_factory.get(idx=2)])
    db_session.flush()

    assert crud.get_monthly_sales(db_session) == {
        date(2026, 2, 1): SalesTotals(return_jpy=330000, net_jpy=329000),
    }


def test_get_monthly_grading_fees_sums_all_companies_by_return_month(
    db_session: Session,
    item_factory: ItemFactory,
    submission_factory: SubmissionFactory,
    grading_record_factory: GradingRecordFactory,
) -> None:
    db_session.add_all(
        [
            item_factory.get(idx=1),
            submission_factory.get(
                idx=1,
                submission_number=1,
                submission_date=date(2025, 11, 1),
                return_date=date(2026, 1, 31),
            ),
            submission_factory.get(
                idx=2,
                submission_number=2,
                submission_company=item_enums.GradingCompany.CGC,
                return_date=date(2026, 1, 1),
            ),
            grading_record_factory.get(idx=1, item_id=1, submission_id=1, grading_fee=3000),
            grading_record_factory.get(idx=2, item_id=1, submission_id=2, grading_fee=200),
        ],
    )
    db_session.flush()

    assert crud.get_monthly_grading_fees(db_session) == {date(2026, 1, 1): 3200}


@pytest.mark.parametrize(
    ('return_date', 'grading_fee'),
    [
        pytest.param(None, 3000, id='no_return_date'),
        pytest.param(date(2026, 1, 1), None, id='no_fee'),
    ],
)
def test_get_monthly_grading_fees_leaves_out_incomplete_records(
    db_session: Session,
    item_factory: ItemFactory,
    submission_factory: SubmissionFactory,
    grading_record_factory: GradingRecordFactory,
    return_date: date | None,
    grading_fee: int | None,
) -> None:
    db_session.add_all(
        [
            item_factory.get(idx=1),
            submission_factory.get(
                idx=1,
                submission_date=date(2025, 11, 1),
                return_date=return_date,
            ),
            grading_record_factory.get(item_id=1, submission_id=1, grading_fee=grading_fee),
        ],
    )
    db_session.flush()

    assert crud.get_monthly_grading_fees(db_session) == {}


def test_get_monthly_misc_adds_remunerations(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    db_session.add(remuneration_factory.get(remuneration_amount_jpy=15000))
    db_session.flush()

    assert crud.get_monthly_misc(db_session) == {date(2026, 3, 1): 15000}


def test_get_monthly_misc_subtracts_refunds_in_jpy(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    db_session.add(refund_factory.get(refund_amount_usd=100.0, usd_to_jpy_rate=150.0))
    db_session.flush()

    assert crud.get_monthly_misc(db_session) == {date(2026, 3, 1): -15000}


def test_get_monthly_misc_subtracts_expenses(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    db_session.add(expense_factory.get(cost_jpy=1000))
    db_session.flush()

    assert crud.get_monthly_misc(db_session) == {date(2026, 3, 1): -1000}


def test_get_monthly_misc_nets_amounts_by_month(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
    refund_factory: RefundFactory,
    expense_factory: ExpenseFactory,
) -> None:
    db_session.add_all(
        [
            remuneration_factory.get(
                remuneration_amount_jpy=20000,
                remuneration_date=date(2026, 3, 1),
            ),
            refund_factory.get(refund_amount_usd=100.0, refund_date=date(2026, 3, 31)),
            expense_factory.get(idx=1, cost_jpy=1000, expense_date=date(2026, 3, 15)),
            expense_factory.get(idx=2, cost_jpy=300, expense_date=date(2026, 4, 1)),
        ],
    )
    db_session.flush()

    assert crud.get_monthly_misc(db_session) == {
        date(2026, 3, 1): 4000,
        date(2026, 4, 1): -300,
    }


def test_get_item_totals_no_items(db_session: Session) -> None:
    assert crud.get_item_totals(db_session) == ItemTotals(0, 0, 0, 0, 0, 0, 0.0)


@pytest.mark.usefixtures('items_for_totals')
def test_get_item_totals_with_search_sums_only_matching_items(
    db_session: Session,
) -> None:
    search_params = schemas.ItemSearch(name='beta')

    assert crud.get_item_totals(db_session, search_params) == ItemTotals(
        purchase_price=2000,
        grading_fees=0,
        total_cost=2000,
        return_jpy=12000,
        net_jpy=10000,
        sold_cost=2000,
        sale_total_usd=100.0,
    )


def test_get_item_totals_with_qualifier_search_sums_only_matching_items(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    db_session.add_all(
        [
            item_factory.get(
                idx=1,
                purchase_price=1000,
                qualifiers=[item_enums.Qualifier.FIRST_EDITION],
            ),
            item_factory.get(idx=2, purchase_price=300, qualifiers=[]),
        ],
    )
    db_session.flush()
    search_params = schemas.ItemSearch(qualifiers=[item_enums.Qualifier.FIRST_EDITION])

    assert crud.get_item_totals(db_session, search_params).purchase_price == 1000


@pytest.mark.parametrize(
    ('selling_platform', 'expected'),
    [
        pytest.param(item_enums.SellingPlatform.EBAY, 150.5, id='usd_platform'),
        pytest.param(item_enums.SellingPlatform.MERCARI, 0.0, id='jpy_platform_excluded'),
    ],
)
def test_get_item_totals_sale_total_usd(
    db_session: Session,
    item_factory: ItemFactory,
    selling_platform: item_enums.SellingPlatform,
    expected: float,
) -> None:
    item = item_factory.get(selling_platform=selling_platform, sale_total=150.5)
    db_session.add(item)
    db_session.flush()

    assert crud.get_item_totals(db_session).sale_total_usd == expected


def test_delete_item_by_id_success(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item_names = ['one', 'two']
    items = [item_factory.get(name=n, idx=i) for i, n in enumerate(item_names)]
    ids = [i.id for i in items]
    db_session.add_all(items)
    db_session.flush()

    result = crud.delete_item_by_id(db_session, ids[-1])
    assert result is True
    assert crud.get_item(db_session, ids[-1]) is None
    assert crud.get_item(db_session, ids[0]) is not None


def test_delete_item_by_id_failure(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item_names = ['one']
    items = [item_factory.get(name=n, idx=i) for i, n in enumerate(item_names)]
    ids = [i.id for i in items]
    db_session.add_all(items)
    db_session.flush()

    result = crud.delete_item_by_id(db_session, ids[-1] + 1)
    assert result is False
    for i in ids:
        assert crud.get_item(db_session, i) is not None


def test_search_for_items_no_filters(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item_names = ['one']
    items = [item_factory.get(name=n, idx=i) for i, n in enumerate(item_names)]
    db_session.add_all(items)
    db_session.flush()

    search_params = schemas.ItemSearch()
    result = crud.search_for_items(db_session, search_params)
    assert len(result) == len(item_names)


def test_search_for_items_returns_newest_first(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    items = [item_factory.get(name='one', idx=i) for i in range(3)]
    db_session.add_all(items)
    db_session.flush()

    result = crud.search_for_items(db_session, schemas.ItemSearch(name='one'))
    assert [r.id for r in result] == [2, 1, 0]


def test_search_for_items_simple_case(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item_names = ['one', 'two']
    items = [item_factory.get(name=n, idx=i) for i, n in enumerate(item_names)]
    db_session.add_all(items)
    db_session.flush()

    search_params = schemas.ItemSearch(name='two')
    result = crud.search_for_items(db_session, search_params)
    assert len(result) == 1
    assert result[0].name == 'two'


@pytest.mark.parametrize(
    ('field', 'stored', 'searched'),
    [
        pytest.param('name', 'Unown', 'unown', id='name_lowercase_search'),
        pytest.param('name', 'unown', 'UNOWN', id='name_uppercase_search'),
        pytest.param('set_name', 'Base Set', 'base SET', id='set_name_mixed_case_search'),
        pytest.param('details', 'Shadowless', 'shadowless', id='details_lowercase_search'),
    ],
)
def test_search_for_items_text_match_ignores_case(
    db_session: Session,
    item_factory: ItemFactory,
    field: str,
    stored: str,
    searched: str,
) -> None:
    match = item_factory.get(idx=1)
    setattr(match, field, stored)
    other = item_factory.get(idx=2)
    setattr(other, field, 'something else')
    db_session.add_all([match, other])
    db_session.flush()

    search_params = schemas.ItemSearch.model_validate({field: searched})
    result = crud.search_for_items(db_session, search_params)
    assert [r.id for r in result] == [match.id]


def test_search_for_items_no_qualifiers_returns_only_items_without_qualifiers(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    plain = item_factory.get(idx=1, name='plain', qualifiers=[])
    qualified = item_factory.get(
        idx=2,
        name='qualified',
        qualifiers=[item_enums.Qualifier.FIRST_EDITION],
    )
    db_session.add_all([plain, qualified])
    db_session.flush()

    search_params = schemas.ItemSearch(no_qualifiers=True)
    result = crud.search_for_items(db_session, search_params)

    assert [item.name for item in result] == ['plain']


def test_search_for_items_multiple_search_criteria(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item_grading_companies = [
        item_enums.GradingCompany.RAW,
        item_enums.GradingCompany.PSA,
        item_enums.GradingCompany.PSA,
    ]
    item_languages = [
        item_enums.Language.KOREAN,
        item_enums.Language.KOREAN,
        item_enums.Language.GERMAN,
    ]
    grades = [None, 9.0, 9.0]
    certs = [None, 1, 1]
    items = [
        item_factory.get(
            idx=i,
            purchase_grading_company=gc,
            language=lang,
            purchase_grade=g,
            purchase_cert=c,
        )
        for i, (gc, lang, g, c) in enumerate(
            zip(
                item_grading_companies,
                item_languages,
                grades,
                certs,
                strict=True,
            ),
        )
    ]
    db_session.add_all(items)
    db_session.flush()

    search_params = schemas.ItemSearch(
        language=item_enums.Language.KOREAN,
        grading_company=item_enums.GradingCompany.PSA,
    )

    result = crud.search_for_items(db_session, search_params)
    assert len(result) == 1
    assert result[0].language == item_enums.Language.KOREAN
    assert result[0].grading_company == item_enums.GradingCompany.PSA


def test_search_for_items_multiple_qualifiers(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item_qualifiers = [
        [item_enums.Qualifier.NON_HOLO],
        [item_enums.Qualifier.NON_HOLO, item_enums.Qualifier.CRYSTAL],
        [item_enums.Qualifier.CRYSTAL],
        [],
    ]
    items = [item_factory.get(idx=i, qualifiers=q) for i, q in enumerate(item_qualifiers)]
    db_session.add_all(items)
    db_session.flush()

    search_params = schemas.ItemSearch(
        qualifiers=[item_enums.Qualifier.NON_HOLO, item_enums.Qualifier.CRYSTAL],
    )
    result = crud.search_for_items(db_session, search_params)
    assert len(result) == 1
    assert result[0].qualifiers == [item_enums.Qualifier.NON_HOLO, item_enums.Qualifier.CRYSTAL]


def test_search_for_items_cracked_from_purchase(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    cracked_flags = [False, False, True]
    items = [item_factory.get(idx=i, cracked_from_purchase=f) for i, f in enumerate(cracked_flags)]
    db_session.add_all(items)
    db_session.flush()

    search_params = schemas.ItemSearch(cracked_from_purchase=True)
    result = crud.search_for_items(db_session, search_params)
    assert len(result) == 1
    assert result[0].cracked_from_purchase is True

    search_params = schemas.ItemSearch(cracked_from_purchase=False)
    result = crud.search_for_items(db_session, search_params)
    assert len(result) == 2
    assert all(item.cracked_from_purchase is False for item in result)


@pytest.mark.parametrize(
    ('company', 'expected_ids'),
    [
        pytest.param(item_enums.GradingCompany.RAW, [1, 4, 5], id='raw'),
        pytest.param(item_enums.GradingCompany.PSA, [3], id='psa'),
        pytest.param(item_enums.GradingCompany.CGC, [2], id='cgc'),
        pytest.param(item_enums.GradingCompany.BGS, [], id='bgs_no_matches'),
    ],
)
def test_search_for_items_grading_company(
    db_session: Session,
    item_factory: ItemFactory,
    item_with_submissions_factory: Callable[..., models.Item],
    company: item_enums.GradingCompany,
    expected_ids: list[int],
) -> None:
    raw_item = item_factory.get(idx=1)
    graded_cgc = item_with_submissions_factory(
        idx=2,
        intent=item_enums.Intent.GRADE,
        submission_companies=[item_enums.GradingCompany.CGC],
        grades=[9.5],
    )
    graded_psa = item_with_submissions_factory(
        idx=3,
        grading_record_ids=[2],
        submission_ids=[2],
        submission_numbers=[2],
        intent=item_enums.Intent.GRADE,
        submission_companies=[item_enums.GradingCompany.PSA],
        grades=[10.0],
    )
    cracked = item_with_submissions_factory(
        idx=4,
        grading_record_ids=[3],
        submission_ids=[3],
        submission_numbers=[3],
        intent=item_enums.Intent.GRADE,
        submission_companies=[item_enums.GradingCompany.PSA],
        grades=[8.0],
        is_cracked_flags=[True],
    )
    awaiting_return = item_with_submissions_factory(
        idx=5,
        grading_record_ids=[4],
        submission_ids=[4],
        submission_numbers=[4],
        intent=item_enums.Intent.GRADE,
        submission_companies=[item_enums.GradingCompany.PSA],
    )
    db_session.add_all([raw_item, graded_cgc, graded_psa, cracked, awaiting_return])
    db_session.flush()

    search_params = schemas.ItemSearch(grading_company=company)
    result = crud.search_for_items(db_session, search_params)

    assert sorted(item.id for item in result) == expected_ids
    assert all(item.grading_company == company for item in result)


@pytest.mark.parametrize(
    ('fees_min', 'fees_max', 'expected_ids'),
    [
        pytest.param(2000, None, [2, 3], id='min_only'),
        pytest.param(None, 2000, [1, 2], id='max_only'),
        pytest.param(1000, 2000, [2], id='min_and_max'),
        pytest.param(6000, None, [], id='no_matches'),
        pytest.param(None, 0, [1], id='unsubmitted_has_zero_fees'),
    ],
)
def test_search_for_items_total_grading_fees(
    db_session: Session,
    item_factory: ItemFactory,
    item_with_submissions_factory: Callable[..., models.Item],
    fees_min: int | None,
    fees_max: int | None,
    expected_ids: list[int],
) -> None:
    no_submission = item_factory.get(idx=1)
    single_fee = item_with_submissions_factory(
        idx=2,
        intent=item_enums.Intent.GRADE,
        grading_fees=[2000],
    )
    two_submissions = item_with_submissions_factory(
        idx=3,
        grading_record_ids=[2, 3],
        submission_ids=[2, 3],
        submission_numbers=[2, 3],
        intent=item_enums.Intent.GRADE,
        grading_fees=[1500, 3000],
    )
    db_session.add_all([no_submission, single_fee, two_submissions])
    db_session.flush()

    search_params = schemas.ItemSearch(
        total_grading_fees_min=fees_min,
        total_grading_fees_max=fees_max,
    )
    result = crud.search_for_items(db_session, search_params)

    assert sorted(item.id for item in result) == expected_ids


@pytest.mark.parametrize(
    ('search', 'expected_ids'),
    [
        pytest.param({'purchase_grading_company': 'PSA'}, [2], id='purchase_company'),
        pytest.param({'purchase_grading_company': 'RAW'}, [1, 3, 4], id='purchase_company_raw'),
        pytest.param({'purchase_grade': '9'}, [2], id='purchase_grade'),
        pytest.param({'in_submission': '1'}, [3], id='in_submission'),
        pytest.param({'in_submission': '2'}, [4], id='in_older_submission'),
        pytest.param({'in_submission': '9'}, [], id='in_unknown_submission'),
        pytest.param({'num_submissions_min': '1'}, [3, 4], id='num_submissions_min'),
        pytest.param({'num_submissions_max': '1'}, [1, 2, 3], id='num_submissions_max'),
        pytest.param({'num_submissions_max': '0'}, [1, 2], id='never_submitted'),
        pytest.param({'cracked_from_submission': 'true'}, [4], id='cracked_from_submission'),
        pytest.param(
            {'cracked_from_submission': 'false'},
            [1, 2, 3],
            id='not_cracked_from_submission',
        ),
    ],
)
def test_search_for_items_purchase_and_submission_filters(
    db_session: Session,
    item_factory: ItemFactory,
    item_with_submissions_factory: Callable[..., models.Item],
    search: dict[str, str],
    expected_ids: list[int],
) -> None:
    raw = item_factory.get(idx=1)
    graded_at_purchase = item_factory.get(
        idx=2,
        purchase_grading_company=item_enums.GradingCompany.PSA,
        purchase_grade=9.0,
        purchase_cert=123,
    )
    submitted_once = item_with_submissions_factory(idx=3, intent=item_enums.Intent.GRADE)
    cracked_then_resubmitted = item_with_submissions_factory(
        idx=4,
        grading_record_ids=[2, 3],
        submission_ids=[2, 3],
        submission_numbers=[2, 3],
        intent=item_enums.Intent.GRADE,
        grades=[8.0, 9.0],
        is_cracked_flags=[True, False],
    )
    db_session.add_all([raw, graded_at_purchase, submitted_once, cracked_then_resubmitted])
    db_session.flush()

    result = crud.search_for_items(db_session, schemas.ItemSearch.model_validate(search))

    assert sorted(item.id for item in result) == expected_ids


@pytest.mark.parametrize(
    ('search', 'expected_ids'),
    [
        pytest.param({'grade_min': '9'}, [3, 4], id='grade_min'),
        pytest.param({'grade_max': '9'}, [2, 3], id='grade_max'),
        pytest.param({'grade_min': '8.5', 'grade_max': '9.5'}, [3], id='grade_min_and_max'),
        pytest.param({'cert_min': '200'}, [3, 4], id='cert_min'),
        pytest.param({'cert_max': '200'}, [2, 3], id='cert_max'),
        pytest.param({'cert_min': '150', 'cert_max': '250'}, [3], id='cert_min_and_max'),
    ],
)
def test_search_for_items_grade_and_cert_ranges(
    db_session: Session,
    item_factory: ItemFactory,
    item_with_submissions_factory: Callable[..., models.Item],
    search: dict[str, str],
    expected_ids: list[int],
) -> None:
    raw = item_factory.get(idx=1)
    graded_at_purchase = item_factory.get(
        idx=2,
        purchase_grading_company=item_enums.GradingCompany.PSA,
        purchase_grade=8.0,
        purchase_cert=100,
    )
    submitted = [
        item_with_submissions_factory(
            idx=idx,
            grading_record_ids=[idx],
            submission_ids=[idx],
            submission_numbers=[idx],
            intent=item_enums.Intent.GRADE,
            grades=[grade],
            certs=[cert],
        )
        for idx, grade, cert in ((3, 9.0, 200), (4, 10.0, 300))
    ]
    db_session.add_all([raw, graded_at_purchase, *submitted])
    db_session.flush()

    result = crud.search_for_items(db_session, schemas.ItemSearch.model_validate(search))

    assert sorted(item.id for item in result) == expected_ids


def test_edit_item_no_item_found(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(idx=1)
    db_session.add(item)
    db_session.flush()
    result = crud.edit_item(db_session, item_id=100, item_update=schemas.ItemUpdate())
    assert result == 404


def test_edit_item_no_changes(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    original_item = item_factory.get()
    db_session.add(original_item)
    db_session.flush()

    result = crud.edit_item(db_session, item_id=original_item.id, item_update=schemas.ItemUpdate())
    assert result == 303

    changed_item = crud.get_item(db_session, original_item.id)
    assert changed_item == original_item


def test_edit_item_single_field(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get()
    db_session.add(item)
    db_session.flush()
    item_changes = schemas.ItemUpdate(name='new_name')

    result = crud.edit_item(db_session, item_id=item.id, item_update=item_changes)
    assert result == 303

    changed_item = crud.get_item(db_session, item.id)
    assert changed_item is not None
    assert changed_item.name == 'new_name'


def test_edit_item_enum_field(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get()
    db_session.add(item)
    db_session.flush()
    item_changes = schemas.ItemUpdate(language=item_enums.Language.INDONESIAN)

    result = crud.edit_item(db_session, item_id=item.id, item_update=item_changes)
    assert result == 303

    changed_item = crud.get_item(db_session, item.id)
    assert changed_item is not None
    assert changed_item.language == item_enums.Language.INDONESIAN


def test_edit_item_multiple_changes(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get()
    db_session.add(item)
    db_session.flush()
    item_changes = schemas.ItemUpdate(
        purchase_grade=10.0,
        purchase_grading_company=item_enums.GradingCompany.BGS,
        purchase_cert=12345678,
    )

    result = crud.edit_item(db_session, item_id=item.id, item_update=item_changes)
    assert result == 303

    changed_item = crud.get_item(db_session, item.id)
    assert changed_item is not None
    assert changed_item.grading_company == item_enums.GradingCompany.BGS
    assert changed_item.grade == 10.0


def test_edit_item_add_new_qualifier(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get()
    db_session.add(item)
    db_session.flush()
    item_changes = schemas.ItemUpdate(qualifiers=[item_enums.Qualifier.CRYSTAL])

    result = crud.edit_item(db_session, item_id=item.id, item_update=item_changes)
    assert result == 303

    changed_item = crud.get_item(db_session, item.id)
    assert changed_item is not None
    assert changed_item.qualifiers == [item_enums.Qualifier.CRYSTAL]


def test_edit_item_leaves_unsupplied_fields_untouched(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(
        qualifiers=[item_enums.Qualifier.CRYSTAL],
        audit_target=True,
        cracked_from_purchase=True,
    )
    db_session.add(item)
    db_session.flush()
    item_changes = schemas.ItemUpdate(name='new_name')

    result = crud.edit_item(db_session, item_id=item.id, item_update=item_changes)
    assert result == 303

    changed_item = crud.get_item(db_session, item.id)
    assert changed_item is not None
    assert changed_item.name == 'new_name'
    assert changed_item.qualifiers == [item_enums.Qualifier.CRYSTAL]
    assert changed_item.audit_target is True
    assert changed_item.cracked_from_purchase is True


def test_edit_item_add_extra_qualifier_to_existing(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(qualifiers=[item_enums.Qualifier.CRYSTAL])
    db_session.add(item)
    db_session.flush()
    # Qualifiers are handled such that the newly added ones should be appended to the existing ones
    new_qualifiers = [*item.qualifiers, item_enums.Qualifier.UNLIMITED]
    item_changes = schemas.ItemUpdate(qualifiers=new_qualifiers)

    result = crud.edit_item(db_session, item_id=item.id, item_update=item_changes)
    assert result == 303

    changed_item = crud.get_item(db_session, item.id)
    assert changed_item is not None
    assert changed_item.qualifiers == [
        item_enums.Qualifier.CRYSTAL,
        item_enums.Qualifier.UNLIMITED,
    ]


def test_edit_item_rejects_invalid_merged_state(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(
        status=item_enums.Status.LISTED,
        intent=item_enums.Intent.SELL,
        list_price=10.0,
        list_type=item_enums.ListingType.FIXED,
        list_date=date(2025, 6, 1),
    )
    db_session.add(item)
    db_session.flush()
    item_changes = schemas.ItemUpdate(
        status=item_enums.Status.STORAGE,
        list_type=item_enums.ListingType.NO_LIST,
    )

    with pytest.raises(ValueError, match='requires the following fields to be null'):
        crud.edit_item(db_session, item_id=item.id, item_update=item_changes)

    unchanged_item = crud.get_item(db_session, item.id)
    assert unchanged_item is not None
    assert unchanged_item.status == item_enums.Status.LISTED
    assert unchanged_item.list_price == 10.0


def test_edit_item_to_submitted_without_active_record_rejected(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(idx=1, intent=item_enums.Intent.GRADE)
    db_session.add(item)
    db_session.flush()

    update = schemas.ItemUpdate(status=item_enums.Status.SUBMITTED)
    with pytest.raises(
        ValueError,
        match='An item can only be set to SUBMITTED by adding it to a submission',
    ):
        crud.edit_item(db_session, item.id, update)

    db_session.refresh(item)
    assert item.status == item_enums.Status.STORAGE


def test_edit_item_graded_item_to_grade_intent_rejected(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
        intent=item_enums.Intent.KEEP,
    )

    update = schemas.ItemUpdate(intent=item_enums.Intent.GRADE)
    with pytest.raises(ValueError, match='cannot have an intent of GRADE'):
        crud.edit_item(db_session, item.id, update)


def test_edit_item_graded_item_to_grade_intent_leaves_intent(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
        intent=item_enums.Intent.KEEP,
    )

    update = schemas.ItemUpdate(intent=item_enums.Intent.GRADE)
    with pytest.raises(ValueError, match='cannot have an intent of GRADE'):
        crud.edit_item(db_session, item.id, update)

    db_session.refresh(item)
    assert item.intent == item_enums.Intent.KEEP


def test_edit_grading_record_returns_303(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.GRADE,
        status=item_enums.Status.SUBMITTED,
    )
    record = item.submissions[0]

    update = schemas.GradingRecordUpdate(grading_fee=1000, grade=9.0, cert=12345)
    assert crud.edit_grading_record(db_session, record.id, update) == 303


def test_edit_grading_record_adding_grade_changes_status_to_storage(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.GRADE,
        status=item_enums.Status.SUBMITTED,
    )
    record = item.submissions[0]

    update = schemas.GradingRecordUpdate(grading_fee=1000, grade=9.0, cert=12345)
    crud.edit_grading_record(db_session, record.id, update)

    db_session.refresh(item)
    assert item.status == item_enums.Status.STORAGE


def test_edit_grading_record_adding_grade_changes_intent_to_keep(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.GRADE,
        status=item_enums.Status.SUBMITTED,
    )
    record = item.submissions[0]

    update = schemas.GradingRecordUpdate(grading_fee=1000, grade=9.0, cert=12345)
    crud.edit_grading_record(db_session, record.id, update)

    db_session.refresh(item)
    assert item.intent == item_enums.Intent.KEEP


def test_edit_grading_record_removing_grade_changes_status_to_submitted(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
        intent=item_enums.Intent.KEEP,
        status=item_enums.Status.STORAGE,
    )
    record = item.submissions[0]

    update = schemas.GradingRecordUpdate(grading_fee=None, grade=None, cert=None)
    crud.edit_grading_record(db_session, record.id, update)

    db_session.refresh(item)
    assert item.status == item_enums.Status.SUBMITTED


def test_edit_grading_record_removing_grade_changes_intent_to_grade(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
        intent=item_enums.Intent.KEEP,
        status=item_enums.Status.STORAGE,
    )
    record = item.submissions[0]

    update = schemas.GradingRecordUpdate(grading_fee=None, grade=None, cert=None)
    crud.edit_grading_record(db_session, record.id, update)

    db_session.refresh(item)
    assert item.intent == item_enums.Intent.GRADE


def test_edit_grading_record_setting_is_cracked_to_false_updates_record(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
        is_cracked_flags=[True],
        intent=item_enums.Intent.GRADE,
    )
    record = item.submissions[0]

    update = schemas.GradingRecordUpdate(is_cracked=False)
    crud.edit_grading_record(db_session, record.id, update)

    db_session.refresh(record)
    assert record.is_cracked is False


def test_edit_grading_record_setting_is_cracked_to_false_leaves_status(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
        is_cracked_flags=[True],
        intent=item_enums.Intent.GRADE,
        status=item_enums.Status.VAULT,
    )
    record = item.submissions[0]

    update = schemas.GradingRecordUpdate(is_cracked=False)
    crud.edit_grading_record(db_session, record.id, update)

    db_session.refresh(item)
    assert item.status == item_enums.Status.VAULT


def test_edit_grading_record_setting_is_cracked_to_false_changes_grade_intent_to_keep(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
        is_cracked_flags=[True],
        intent=item_enums.Intent.GRADE,
    )
    record = item.submissions[0]

    update = schemas.GradingRecordUpdate(is_cracked=False)
    crud.edit_grading_record(db_session, record.id, update)

    db_session.refresh(item)
    assert item.intent == item_enums.Intent.KEEP


def test_edit_grading_record_setting_is_cracked_to_false_leaves_non_grade_intent(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
        is_cracked_flags=[True],
        intent=item_enums.Intent.SELL,
    )
    record = item.submissions[0]

    update = schemas.GradingRecordUpdate(is_cracked=False)
    crud.edit_grading_record(db_session, record.id, update)

    db_session.refresh(item)
    assert item.intent == item_enums.Intent.SELL


def test_edit_grading_record_setting_is_cracked_to_false_on_older_record_rejected(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        grading_record_ids=[1, 2],
        submission_ids=[1, 2],
        submission_numbers=[1, 2],
        grading_fees=[1000, 1000],
        grades=[8.0, 9.0],
        certs=[111, 222],
        is_cracked_flags=[True, True],
        intent=item_enums.Intent.GRADE,
    )
    older_record = min(item.submissions, key=lambda s: s.submission_number)

    update = schemas.GradingRecordUpdate(is_cracked=False)
    with pytest.raises(ValueError, match='must stay marked as cracked'):
        crud.edit_grading_record(db_session, older_record.id, update)


def test_edit_grading_record_setting_is_cracked_to_false_on_older_record_leaves_record_cracked(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        grading_record_ids=[1, 2],
        submission_ids=[1, 2],
        submission_numbers=[1, 2],
        grading_fees=[1000, 1000],
        grades=[8.0, 9.0],
        certs=[111, 222],
        is_cracked_flags=[True, True],
        intent=item_enums.Intent.GRADE,
    )
    older_record = min(item.submissions, key=lambda s: s.submission_number)

    update = schemas.GradingRecordUpdate(is_cracked=False)
    with pytest.raises(ValueError, match='must stay marked as cracked'):
        crud.edit_grading_record(db_session, older_record.id, update)

    db_session.refresh(older_record)
    assert older_record.is_cracked is True


def test_edit_grading_record_setting_is_cracked_to_false_on_older_record_leaves_intent(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        grading_record_ids=[1, 2],
        submission_ids=[1, 2],
        submission_numbers=[1, 2],
        grading_fees=[1000, 1000],
        grades=[8.0, 9.0],
        certs=[111, 222],
        is_cracked_flags=[True, True],
        intent=item_enums.Intent.GRADE,
    )
    older_record = min(item.submissions, key=lambda s: s.submission_number)

    update = schemas.GradingRecordUpdate(is_cracked=False)
    with pytest.raises(ValueError, match='must stay marked as cracked'):
        crud.edit_grading_record(db_session, older_record.id, update)

    db_session.refresh(item)
    assert item.intent == item_enums.Intent.GRADE


def test_edit_grading_record_setting_is_cracked_to_false_on_latest_record_allowed(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        grading_record_ids=[1, 2],
        submission_ids=[1, 2],
        submission_numbers=[1, 2],
        grading_fees=[1000, 1000],
        grades=[8.0, 9.0],
        certs=[111, 222],
        is_cracked_flags=[True, True],
        intent=item_enums.Intent.GRADE,
    )
    latest_record = max(item.submissions, key=lambda s: s.submission_number)

    update = schemas.GradingRecordUpdate(is_cracked=False)
    crud.edit_grading_record(db_session, latest_record.id, update)

    db_session.refresh(latest_record)
    assert latest_record.is_cracked is False


def test_edit_grading_record_setting_is_cracked_to_false_on_latest_record_changes_intent_to_keep(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        grading_record_ids=[1, 2],
        submission_ids=[1, 2],
        submission_numbers=[1, 2],
        grading_fees=[1000, 1000],
        grades=[8.0, 9.0],
        certs=[111, 222],
        is_cracked_flags=[True, True],
        intent=item_enums.Intent.GRADE,
    )
    latest_record = max(item.submissions, key=lambda s: s.submission_number)

    update = schemas.GradingRecordUpdate(is_cracked=False)
    crud.edit_grading_record(db_session, latest_record.id, update)

    db_session.refresh(item)
    assert item.intent == item_enums.Intent.KEEP


def test_edit_grading_record_changing_grade_leaves_intent(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
        intent=item_enums.Intent.SELL,
    )
    record = item.submissions[0]

    update = schemas.GradingRecordUpdate(grade=10.0)
    crud.edit_grading_record(db_session, record.id, update)

    db_session.refresh(item)
    assert item.intent == item_enums.Intent.SELL


def test_get_total_number_of_submissions_no_subs(db_session: Session) -> None:
    result = crud.get_total_number_of_submissions(db_session)
    assert result == 0


def test_get_total_number_of_submissions(
    db_session: Session,
    submission_factory: SubmissionFactory,
) -> None:
    submission = submission_factory.get()
    db_session.add(submission)
    db_session.flush()

    result = crud.get_total_number_of_submissions(db_session)
    assert result == 1


def test_count_grading_records_no_records(db_session: Session) -> None:
    result = crud.count_grading_records(db_session)
    assert result == 0


def test_count_grading_records_no_search_counts_all_records(
    db_session: Session,
    item_factory: ItemFactory,
    submission_factory: SubmissionFactory,
    grading_record_factory: GradingRecordFactory,
) -> None:
    item = item_factory.get()
    submission = submission_factory.get()

    db_session.add_all([item, submission])
    db_session.flush()

    grading_record = grading_record_factory.get(
        item_id=item.id,
        submission_id=submission.id,
    )
    db_session.add(grading_record)
    db_session.flush()

    result = crud.count_grading_records(db_session)
    assert result == 1


@pytest.mark.usefixtures('records_across_submissions')
def test_search_for_grading_records_orders_by_submission_then_record(
    db_session: Session,
) -> None:
    result = crud.search_for_grading_records(db_session, schemas.GradingRecordSearch())

    assert [r.id for r in result] == [4, 3, 1, 5, 2]


@pytest.mark.usefixtures('records_across_submissions')
def test_search_for_grading_records_before_returns_only_later_records(
    db_session: Session,
) -> None:
    result = crud.search_for_grading_records(
        db_session, schemas.GradingRecordSearch(), before=(2, 3)
    )

    assert [r.id for r in result] == [1, 5, 2]


@pytest.mark.usefixtures('records_across_submissions')
def test_search_for_grading_records_limit(db_session: Session) -> None:
    result = crud.search_for_grading_records(db_session, schemas.GradingRecordSearch(), limit=2)

    assert [r.id for r in result] == [4, 3]


def test_search_for_grading_records_no_records(db_session: Session) -> None:
    assert crud.search_for_grading_records(db_session, schemas.GradingRecordSearch()) == []


@pytest.mark.parametrize(
    ('search', 'expected_ids'),
    [
        pytest.param({}, [3, 2, 1], id='no_filters'),
        pytest.param({'name': 'golem'}, [2, 1], id='name_ignores_case'),
        pytest.param({'language': 'ENGLISH'}, [3], id='language'),
        pytest.param({'qualifiers': ['CRYSTAL']}, [3], id='qualifiers'),
        pytest.param({'no_qualifiers': 'true'}, [2, 1], id='no_qualifiers'),
        pytest.param({'item_id': '2'}, [3], id='item_id'),
        pytest.param({'submission_number': '20'}, [2], id='submission_number'),
        pytest.param({'submission_company': 'CGC'}, [3], id='submission_company'),
        pytest.param({'submission_date_min': '2025-02-01'}, [3, 2], id='submission_date_min'),
        pytest.param({'submission_date_max': '2025-02-01'}, [2, 1], id='submission_date_max'),
        pytest.param({'grade_max': '8'}, [1], id='grade_of_cracked_record'),
        pytest.param({'grade_min': '8.5'}, [2], id='grade_min'),
        pytest.param({'grade_min': '8', 'grade_max': '9'}, [2, 1], id='grade_min_and_max'),
        pytest.param({'cert_min': '222'}, [2], id='cert_min'),
        pytest.param({'cert_max': '111'}, [1], id='cert_max'),
        pytest.param({'is_cracked': 'true'}, [1], id='cracked'),
        pytest.param({'is_cracked': 'false'}, [3, 2], id='not_cracked'),
        pytest.param({'card_cost_max': '0'}, [1], id='cracked_record_has_no_card_cost'),
        pytest.param({'grading_fee_min': '2000'}, [2], id='grading_fee'),
        pytest.param({'total_cost_max': '1000'}, [1], id='total_cost_max'),
        pytest.param({'total_cost_min': '5000'}, [3], id='total_cost_without_fee'),
        pytest.param({'return_jpy_min': '0'}, [2], id='return_jpy_leaves_out_cracked_record'),
        pytest.param({'net_jpy_min': '1700', 'net_jpy_max': '1700'}, [2], id='net_jpy'),
        pytest.param({'name': 'Unown', 'cert_min': '222'}, [], id='all_criteria_must_match'),
    ],
)
@pytest.mark.usefixtures('records_for_search')
def test_search_for_grading_records_filters(
    db_session: Session,
    search: dict[str, object],
    expected_ids: list[int],
) -> None:
    search_params = schemas.GradingRecordSearch.model_validate(search)

    result = crud.search_for_grading_records(db_session, search_params)

    assert [r.id for r in result] == expected_ids


@pytest.mark.usefixtures('records_for_search')
def test_search_for_grading_records_before_applies_search(db_session: Session) -> None:
    result = crud.search_for_grading_records(
        db_session,
        schemas.GradingRecordSearch(name='Golem'),
        before=(20, 2),
    )

    assert [r.id for r in result] == [1]


@pytest.mark.usefixtures('records_for_search')
def test_count_grading_records_counts_only_matching_records(db_session: Session) -> None:
    search_params = schemas.GradingRecordSearch(name='Golem')

    assert crud.count_grading_records(db_session, search_params) == 2


def test_get_max_sub_number_no_subs(db_session: Session) -> None:
    result = crud.get_max_sub_number(db_session)
    assert result == 0


def test_get_max_sub_number(
    db_session: Session,
    submission_factory: SubmissionFactory,
) -> None:
    submission = submission_factory.get()
    db_session.add(submission)
    db_session.flush()

    result = crud.get_max_sub_number(db_session)
    assert result == 1


def test_get_max_sub_number_with_skipped_number(
    db_session: Session,
    submission_factory: SubmissionFactory,
) -> None:
    sub_ids = [0, 1]
    sub_nums = [1, 3]
    submissions = [
        submission_factory.get(idx=i, submission_number=s)
        for i, s in zip(sub_ids, sub_nums, strict=True)
    ]
    db_session.add_all(submissions)
    db_session.flush()

    result = crud.get_max_sub_number(db_session)
    assert result == max(sub_nums)


def test_create_submission_duplicate_item_ids_rejected(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(idx=1, intent=item_enums.Intent.GRADE)
    db_session.add(item)
    db_session.flush()

    submission_summary = schemas.SubmissionCreate(
        submission_number=1,
        submission_company=item_enums.GradingCompany.PSA,
    )

    with pytest.raises(
        ValueError,
        match='Cannot add the same item to a submission more than once',
    ):
        crud.create_submission(db_session, submission_summary, [item.id, item.id])

    assert crud.get_max_sub_number(db_session) == 0
    db_session.refresh(item)
    assert item.status == item_enums.Status.STORAGE


def test_create_submission_item_with_non_cracked_record_rejected(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
        intent=item_enums.Intent.GRADE,
    )

    submission_summary = schemas.SubmissionCreate(
        submission_number=2,
        submission_company=item_enums.GradingCompany.PSA,
    )
    with pytest.raises(ValueError, match='has a grading record that is not marked as cracked'):
        crud.create_submission(db_session, submission_summary, [item.id])


def test_create_submission_item_with_non_cracked_record_leaves_status(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
        intent=item_enums.Intent.GRADE,
    )

    submission_summary = schemas.SubmissionCreate(
        submission_number=2,
        submission_company=item_enums.GradingCompany.PSA,
    )
    with pytest.raises(ValueError, match='has a grading record that is not marked as cracked'):
        crud.create_submission(db_session, submission_summary, [item.id])

    db_session.refresh(item)
    assert item.status == item_enums.Status.STORAGE


def test_create_submission_item_with_non_cracked_record_adds_no_grading_record(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
        intent=item_enums.Intent.GRADE,
    )

    submission_summary = schemas.SubmissionCreate(
        submission_number=2,
        submission_company=item_enums.GradingCompany.PSA,
    )
    with pytest.raises(ValueError, match='has a grading record that is not marked as cracked'):
        crud.create_submission(db_session, submission_summary, [item.id])

    db_session.refresh(item)
    assert len(item.submissions) == 1


def test_create_submission_item_with_cracked_record_changes_status_to_submitted(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
        is_cracked_flags=[True],
        intent=item_enums.Intent.GRADE,
    )

    submission_summary = schemas.SubmissionCreate(
        submission_number=2,
        submission_company=item_enums.GradingCompany.PSA,
    )
    crud.create_submission(db_session, submission_summary, [item.id])

    db_session.refresh(item)
    assert item.status == item_enums.Status.SUBMITTED


def test_create_submission_item_with_cracked_record_adds_grading_record(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
        is_cracked_flags=[True],
        intent=item_enums.Intent.GRADE,
    )

    submission_summary = schemas.SubmissionCreate(
        submission_number=2,
        submission_company=item_enums.GradingCompany.PSA,
    )
    crud.create_submission(db_session, submission_summary, [item.id])

    db_session.refresh(item)
    assert len(item.submissions) == 2


def test_create_submission_sets_item_to_submitted(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(idx=1, intent=item_enums.Intent.GRADE)
    db_session.add(item)
    db_session.flush()

    submission_summary = schemas.SubmissionCreate(
        submission_number=1,
        submission_company=item_enums.GradingCompany.PSA,
        submission_date=date(2026, 1, 1),
    )
    crud.create_submission(db_session, submission_summary, [item.id])

    db_session.refresh(item)
    assert item.status == item_enums.Status.SUBMITTED
    assert len(item.submissions) == 1
    assert item.submissions[0].grade is None
    assert item.submissions[0].is_cracked is False


def test_edit_submission_return_date_before_submission_date_rejected(
    db_session: Session,
    submission_factory: SubmissionFactory,
) -> None:
    submission = submission_factory.get(submission_date=date(2026, 1, 10))
    db_session.add(submission)
    db_session.flush()

    with pytest.raises(ValueError, match='Return date cannot be before submission date'):
        crud.edit_submission_single_field(
            db_session,
            submission.id,
            'return_date',
            date(2026, 1, 5),
        )

    db_session.refresh(submission)
    assert submission.return_date is None


def test_edit_submission_submission_date_after_return_date_rejected(
    db_session: Session,
    submission_factory: SubmissionFactory,
) -> None:
    submission = submission_factory.get(return_date=date(2026, 1, 10))
    db_session.add(submission)
    db_session.flush()

    with pytest.raises(ValueError, match='Return date cannot be before submission date'):
        crud.edit_submission_single_field(
            db_session,
            submission.id,
            'submission_date',
            date(2026, 1, 20),
        )

    db_session.refresh(submission)
    assert submission.submission_date is None


def test_edit_submission_return_date_on_or_after_submission_date_allowed(
    db_session: Session,
    submission_factory: SubmissionFactory,
) -> None:
    submission = submission_factory.get(submission_date=date(2026, 1, 10))
    db_session.add(submission)
    db_session.flush()

    crud.edit_submission_single_field(
        db_session,
        submission.id,
        'return_date',
        date(2026, 1, 10),
    )

    db_session.refresh(submission)
    assert submission.return_date == date(2026, 1, 10)


def test_delete_grading_record_returns_unsold_item_to_storage(
    db_session: Session,
    item_factory: ItemFactory,
    submission_factory: SubmissionFactory,
    grading_record_factory: GradingRecordFactory,
) -> None:
    item = item_factory.get(idx=1, status=item_enums.Status.SUBMITTED)
    submission = submission_factory.get(idx=1)
    db_session.add_all([item, submission])
    db_session.flush()
    record = grading_record_factory.get(idx=1, item_id=item.id, submission_id=submission.id)
    db_session.add(record)
    db_session.flush()

    assert crud.delete_grading_record_by_id(db_session, record.id) is True

    db_session.refresh(item)
    assert item.status == item_enums.Status.STORAGE


def test_delete_grading_record_keeps_sold_item_closed(
    db_session: Session,
    item_factory: ItemFactory,
    submission_factory: SubmissionFactory,
    grading_record_factory: GradingRecordFactory,
) -> None:
    item = item_factory.get(
        idx=1,
        status=item_enums.Status.CLOSED,
        list_type=item_enums.ListingType.AUCTION,
        list_price=2000.0,
        list_date=date(2026, 1, 1),
        sale_total=3000.0,
        sale_date=date(2026, 2, 1),
        shipping=500.0,
        sale_fee=300.0,
        jpy_exchange_rate=150.0,
    )
    submission = submission_factory.get(idx=1)
    db_session.add_all([item, submission])
    db_session.flush()
    record = grading_record_factory.get(
        idx=1,
        item_id=item.id,
        submission_id=submission.id,
        grading_fee=1000,
        grade=9.0,
        cert=12345,
    )
    db_session.add(record)
    db_session.flush()

    assert crud.delete_grading_record_by_id(db_session, record.id) is True

    db_session.refresh(item)
    assert item.status == item_enums.Status.CLOSED
    assert item.sale_total == 3000.0


def test_delete_grading_record_keeps_listed_item_listed(
    db_session: Session,
    item_factory: ItemFactory,
    submission_factory: SubmissionFactory,
    grading_record_factory: GradingRecordFactory,
) -> None:
    item = item_factory.get(
        idx=1,
        status=item_enums.Status.LISTED,
        list_type=item_enums.ListingType.AUCTION,
        list_price=2000.0,
        list_date=date(2026, 1, 1),
    )
    submission = submission_factory.get(idx=1)
    db_session.add_all([item, submission])
    db_session.flush()
    record = grading_record_factory.get(
        idx=1,
        item_id=item.id,
        submission_id=submission.id,
        grading_fee=1000,
        grade=9.0,
        cert=12345,
    )
    db_session.add(record)
    db_session.flush()

    assert crud.delete_grading_record_by_id(db_session, record.id) is True

    db_session.refresh(item)
    assert item.status == item_enums.Status.LISTED
    assert item.list_price == 2000.0


@pytest.mark.parametrize(
    'status',
    [
        pytest.param(item_enums.Status.VAULT, id='vault'),
        pytest.param(item_enums.Status.ORDER, id='order'),
    ],
)
def test_delete_grading_record_leaves_status(
    db_session: Session,
    item_factory: ItemFactory,
    submission_factory: SubmissionFactory,
    grading_record_factory: GradingRecordFactory,
    status: item_enums.Status,
) -> None:
    item = item_factory.get(idx=1, status=status, intent=item_enums.Intent.KEEP)
    submission = submission_factory.get(idx=1)
    db_session.add_all([item, submission])
    db_session.flush()
    record = grading_record_factory.get(
        idx=1,
        item_id=item.id,
        submission_id=submission.id,
        grading_fee=1000,
        grade=9.0,
        cert=12345,
    )
    db_session.add(record)
    db_session.flush()

    crud.delete_grading_record_by_id(db_session, record.id)

    db_session.refresh(item)
    assert item.status == status


def test_create_refund_adds_one_row(
    db_session: Session,
    refund_create_factory: RefundCreateFactory,
) -> None:
    crud.create_refund(db_session, refund_create_factory.get())
    assert db_session.query(models.Refund).count() == 1


def test_create_refund_assigns_id(
    db_session: Session,
    refund_create_factory: RefundCreateFactory,
) -> None:
    db_refund = crud.create_refund(db_session, refund_create_factory.get())
    assert db_refund.id is not None


def test_create_refund_stores_given_values(
    db_session: Session,
    refund_create_factory: RefundCreateFactory,
) -> None:
    refund = refund_create_factory.get(
        refund_amount_usd=120.0,
        refund_date=date(2026, 4, 2),
        refund_reason=item_enums.RefundReason.DAMAGE,
        usd_to_jpy_rate=155.0,
    )
    db_refund = crud.create_refund(db_session, refund)
    db_session.expire_all()

    assert column_values(db_refund) == refund.to_model_kwargs()


def test_create_refund_linked_to_item_loads_item(
    db_session: Session,
    item_factory: ItemFactory,
    refund_create_factory: RefundCreateFactory,
) -> None:
    item = item_factory.get(idx=1)
    db_session.add(item)
    db_session.flush()

    db_refund = crud.create_refund(db_session, refund_create_factory.get(item_id=item.id))
    assert db_refund.item is item


def test_create_refund_calculates_refund_amount_jpy(
    db_session: Session,
    refund_create_factory: RefundCreateFactory,
) -> None:
    refund = refund_create_factory.get(refund_amount_usd=100.0, usd_to_jpy_rate=150.0)
    db_refund = crud.create_refund(db_session, refund)
    assert db_refund.refund_amount_jpy == 15000


def test_get_refund_returns_correct_refund(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refunds = [refund_factory.get(idx=i) for i in (1, 2)]
    db_session.add_all(refunds)
    db_session.flush()

    result = crud.get_refund(db_session, refunds[-1].id)
    assert result is not None
    assert result.id == refunds[-1].id


def test_get_refund_no_refund(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get(idx=1)
    db_session.add(refund)
    db_session.flush()

    assert crud.get_refund(db_session, refund.id + 1) is None


def test_get_newest_refunds_returns_in_descending_date_order(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund_dates = [date(2026, 1, 1), date(2026, 3, 1), date(2026, 2, 1)]
    refunds = [
        refund_factory.get(idx=i, refund_date=d) for i, d in enumerate(refund_dates, start=1)
    ]
    db_session.add_all(refunds)
    db_session.flush()

    result = crud.get_newest_refunds(db_session)
    assert [r.refund_date for r in result] == sorted(refund_dates, reverse=True)


def test_get_newest_refunds_orders_same_date_by_id(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refunds = [refund_factory.get(idx=i) for i in (2, 3, 1)]
    db_session.add_all(refunds)
    db_session.flush()

    result = crud.get_newest_refunds(db_session)
    assert [r.id for r in result] == [3, 2, 1]


def test_get_newest_refunds_skip(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund_dates = [date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)]
    refunds = [
        refund_factory.get(idx=i, refund_date=d) for i, d in enumerate(refund_dates, start=1)
    ]
    db_session.add_all(refunds)
    db_session.flush()

    result = crud.get_newest_refunds(db_session, skip=1)
    assert [r.refund_date for r in result] == [date(2026, 2, 1), date(2026, 1, 1)]


def test_get_newest_refunds_limit(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund_dates = [date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)]
    refunds = [
        refund_factory.get(idx=i, refund_date=d) for i, d in enumerate(refund_dates, start=1)
    ]
    db_session.add_all(refunds)
    db_session.flush()

    result = crud.get_newest_refunds(db_session, limit=1)
    assert [r.refund_date for r in result] == [date(2026, 3, 1)]


def test_get_total_number_of_refunds(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refunds = [refund_factory.get(idx=i) for i in (1, 2)]
    db_session.add_all(refunds)
    db_session.flush()

    assert crud.get_total_number_of_refunds(db_session) == len(refunds)


def test_delete_refund_by_id_returns_true(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get(idx=1)
    db_session.add(refund)
    db_session.flush()

    assert crud.delete_refund_by_id(db_session, refund.id) is True


def test_delete_refund_by_id_removes_refund(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get(idx=1)
    db_session.add(refund)
    db_session.flush()

    crud.delete_refund_by_id(db_session, refund.id)
    assert crud.get_refund(db_session, refund.id) is None


def test_delete_refund_by_id_leaves_other_refund(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refunds = [refund_factory.get(idx=i) for i in (1, 2)]
    db_session.add_all(refunds)
    db_session.flush()

    crud.delete_refund_by_id(db_session, refunds[-1].id)
    assert crud.get_refund(db_session, refunds[0].id) is not None


def test_delete_refund_by_id_no_refund_returns_false(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get(idx=1)
    db_session.add(refund)
    db_session.flush()

    assert crud.delete_refund_by_id(db_session, refund.id + 1) is False


def test_delete_refund_by_id_no_refund_leaves_existing_refund(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get(idx=1)
    db_session.add(refund)
    db_session.flush()

    crud.delete_refund_by_id(db_session, refund.id + 1)
    assert crud.get_refund(db_session, refund.id) is not None


def test_delete_refund_leaves_linked_item(
    db_session: Session,
    item_factory: ItemFactory,
    refund_factory: RefundFactory,
) -> None:
    item = item_factory.get(idx=1)
    db_session.add(item)
    db_session.flush()
    refund = refund_factory.get(idx=1, item_id=item.id)
    db_session.add(refund)
    db_session.flush()

    crud.delete_refund_by_id(db_session, refund.id)
    assert crud.get_item(db_session, item.id) is not None


def test_edit_refund_no_refund_found(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get(idx=1)
    db_session.add(refund)
    db_session.flush()

    result = crud.edit_refund(
        db_session,
        refund_id=100,
        refund_update=schemas.RefundUpdate(),
    )
    assert result == 404


def test_edit_refund_returns_303(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get(idx=1)
    db_session.add(refund)
    db_session.flush()

    result = crud.edit_refund(
        db_session,
        refund_id=refund.id,
        refund_update=schemas.RefundUpdate(refund_amount_usd=250.0),
    )
    assert result == 303


def test_edit_refund_no_changes_leaves_all_fields(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get(idx=1)
    db_session.add(refund)
    db_session.flush()
    original_fields = column_values(refund)

    crud.edit_refund(
        db_session,
        refund_id=refund.id,
        refund_update=schemas.RefundUpdate(),
    )
    db_session.expire_all()

    assert column_values(refund) == original_fields


def test_edit_refund_changes_refund_amount_usd(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get(idx=1)
    db_session.add(refund)
    db_session.flush()

    crud.edit_refund(
        db_session,
        refund_id=refund.id,
        refund_update=schemas.RefundUpdate(refund_amount_usd=250.0),
    )
    assert refund.refund_amount_usd == 250.0


def test_edit_refund_leaves_refund_date(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get(idx=1, refund_date=date(2026, 5, 5))
    db_session.add(refund)
    db_session.flush()

    crud.edit_refund(
        db_session,
        refund_id=refund.id,
        refund_update=schemas.RefundUpdate(refund_amount_usd=250.0),
    )
    assert refund.refund_date == date(2026, 5, 5)


def test_edit_refund_changes_refund_reason(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get(idx=1)
    db_session.add(refund)
    db_session.flush()

    crud.edit_refund(
        db_session,
        refund_id=refund.id,
        refund_update=schemas.RefundUpdate(refund_reason=item_enums.RefundReason.DAMAGE),
    )
    assert refund.refund_reason == item_enums.RefundReason.DAMAGE


def test_edit_refund_multiple_changes(
    db_session: Session,
    item_factory: ItemFactory,
    refund_factory: RefundFactory,
) -> None:
    item = item_factory.get(idx=1)
    db_session.add(item)
    db_session.flush()
    refund = refund_factory.get(idx=1)
    db_session.add(refund)
    db_session.flush()
    refund_update = schemas.RefundUpdate(
        item_id=item.id,
        refund_amount_usd=200.0,
        refund_date=date(2026, 4, 2),
        refund_reason=item_enums.RefundReason.LOSS,
        usd_to_jpy_rate=160.0,
    )

    crud.edit_refund(db_session, refund_id=refund.id, refund_update=refund_update)
    db_session.expire_all()

    assert column_values(refund) == refund_update.to_model_kwargs()


def test_edit_refund_changes_refund_amount_jpy(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get(idx=1, refund_amount_usd=100.0, usd_to_jpy_rate=150.0)
    db_session.add(refund)
    db_session.flush()

    crud.edit_refund(
        db_session,
        refund_id=refund.id,
        refund_update=schemas.RefundUpdate(refund_amount_usd=200.0, usd_to_jpy_rate=160.0),
    )
    assert refund.refund_amount_jpy == 32000


def test_edit_refund_changes_item_id_to_none(
    db_session: Session,
    item_factory: ItemFactory,
    refund_factory: RefundFactory,
) -> None:
    item = item_factory.get(idx=1)
    db_session.add(item)
    db_session.flush()
    refund = refund_factory.get(idx=1, item_id=item.id)
    db_session.add(refund)
    db_session.flush()

    crud.edit_refund(
        db_session,
        refund_id=refund.id,
        refund_update=schemas.RefundUpdate(item_id=None),
    )
    assert refund.item_id is None


def test_edit_refund_cleared_required_field_raises(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get(idx=1)
    db_session.add(refund)
    db_session.flush()

    with pytest.raises(ValueError, match='cannot be removed'):
        crud.edit_refund(
            db_session,
            refund_id=refund.id,
            refund_update=schemas.RefundUpdate(refund_amount_usd=None),
        )


def test_edit_refund_cleared_required_field_leaves_refund_amount_usd(
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get(idx=1, refund_amount_usd=175.0)
    db_session.add(refund)
    db_session.flush()

    with pytest.raises(ValueError, match='cannot be removed'):
        crud.edit_refund(
            db_session,
            refund_id=refund.id,
            refund_update=schemas.RefundUpdate(refund_amount_usd=None),
        )
    assert refund.refund_amount_usd == 175.0


def test_create_remuneration_adds_one_row(
    db_session: Session,
    remuneration_create_factory: RemunerationCreateFactory,
) -> None:
    crud.create_remuneration(db_session, remuneration_create_factory.get())
    assert db_session.query(models.Remuneration).count() == 1


def test_create_remuneration_assigns_id(
    db_session: Session,
    remuneration_create_factory: RemunerationCreateFactory,
) -> None:
    db_remuneration = crud.create_remuneration(db_session, remuneration_create_factory.get())
    assert db_remuneration.id is not None


def test_create_remuneration_stores_given_values(
    db_session: Session,
    remuneration_create_factory: RemunerationCreateFactory,
) -> None:
    remuneration = remuneration_create_factory.get(
        remuneration_amount_jpy=32000,
        remuneration_date=date(2026, 4, 2),
        remuneration_source=item_enums.RemunerationSource.EBAY,
    )
    db_remuneration = crud.create_remuneration(db_session, remuneration)
    db_session.expire_all()

    assert column_values(db_remuneration) == remuneration.to_model_kwargs()


def test_create_remuneration_linked_to_item_loads_item(
    db_session: Session,
    item_factory: ItemFactory,
    remuneration_create_factory: RemunerationCreateFactory,
) -> None:
    item = item_factory.get(idx=1)
    db_session.add(item)
    db_session.flush()

    db_remuneration = crud.create_remuneration(
        db_session, remuneration_create_factory.get(item_id=item.id)
    )
    assert db_remuneration.item is item


def test_get_remuneration_returns_correct_remuneration(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remunerations = [remuneration_factory.get(idx=i) for i in (1, 2)]
    db_session.add_all(remunerations)
    db_session.flush()

    result = crud.get_remuneration(db_session, remunerations[-1].id)
    assert result is not None
    assert result.id == remunerations[-1].id


def test_get_remuneration_no_remuneration(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get(idx=1)
    db_session.add(remuneration)
    db_session.flush()

    assert crud.get_remuneration(db_session, remuneration.id + 1) is None


def test_get_newest_remunerations_returns_in_descending_date_order(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration_dates = [date(2026, 1, 1), date(2026, 3, 1), date(2026, 2, 1)]
    remunerations = [
        remuneration_factory.get(idx=i, remuneration_date=d)
        for i, d in enumerate(remuneration_dates, start=1)
    ]
    db_session.add_all(remunerations)
    db_session.flush()

    result = crud.get_newest_remunerations(db_session)
    assert [r.remuneration_date for r in result] == sorted(remuneration_dates, reverse=True)


def test_get_newest_remunerations_orders_same_date_by_id(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remunerations = [remuneration_factory.get(idx=i) for i in (2, 3, 1)]
    db_session.add_all(remunerations)
    db_session.flush()

    result = crud.get_newest_remunerations(db_session)
    assert [r.id for r in result] == [3, 2, 1]


def test_get_newest_remunerations_skip(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration_dates = [date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)]
    remunerations = [
        remuneration_factory.get(idx=i, remuneration_date=d)
        for i, d in enumerate(remuneration_dates, start=1)
    ]
    db_session.add_all(remunerations)
    db_session.flush()

    result = crud.get_newest_remunerations(db_session, skip=1)
    assert [r.remuneration_date for r in result] == [date(2026, 2, 1), date(2026, 1, 1)]


def test_get_newest_remunerations_limit(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration_dates = [date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)]
    remunerations = [
        remuneration_factory.get(idx=i, remuneration_date=d)
        for i, d in enumerate(remuneration_dates, start=1)
    ]
    db_session.add_all(remunerations)
    db_session.flush()

    result = crud.get_newest_remunerations(db_session, limit=1)
    assert [r.remuneration_date for r in result] == [date(2026, 3, 1)]


def test_get_total_number_of_remunerations(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remunerations = [remuneration_factory.get(idx=i) for i in (1, 2)]
    db_session.add_all(remunerations)
    db_session.flush()

    assert crud.get_total_number_of_remunerations(db_session) == len(remunerations)


def test_delete_remuneration_by_id_returns_true(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get(idx=1)
    db_session.add(remuneration)
    db_session.flush()

    assert crud.delete_remuneration_by_id(db_session, remuneration.id) is True


def test_delete_remuneration_by_id_removes_remuneration(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get(idx=1)
    db_session.add(remuneration)
    db_session.flush()

    crud.delete_remuneration_by_id(db_session, remuneration.id)
    assert crud.get_remuneration(db_session, remuneration.id) is None


def test_delete_remuneration_by_id_leaves_other_remuneration(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remunerations = [remuneration_factory.get(idx=i) for i in (1, 2)]
    db_session.add_all(remunerations)
    db_session.flush()

    crud.delete_remuneration_by_id(db_session, remunerations[-1].id)
    assert crud.get_remuneration(db_session, remunerations[0].id) is not None


def test_delete_remuneration_by_id_no_remuneration_returns_false(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get(idx=1)
    db_session.add(remuneration)
    db_session.flush()

    assert crud.delete_remuneration_by_id(db_session, remuneration.id + 1) is False


def test_delete_remuneration_by_id_no_remuneration_leaves_existing_remuneration(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get(idx=1)
    db_session.add(remuneration)
    db_session.flush()

    crud.delete_remuneration_by_id(db_session, remuneration.id + 1)
    assert crud.get_remuneration(db_session, remuneration.id) is not None


def test_delete_remuneration_leaves_linked_item(
    db_session: Session,
    item_factory: ItemFactory,
    remuneration_factory: RemunerationFactory,
) -> None:
    item = item_factory.get(idx=1)
    db_session.add(item)
    db_session.flush()
    remuneration = remuneration_factory.get(idx=1, item_id=item.id)
    db_session.add(remuneration)
    db_session.flush()

    crud.delete_remuneration_by_id(db_session, remuneration.id)
    assert crud.get_item(db_session, item.id) is not None


def test_edit_remuneration_no_remuneration_found(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get(idx=1)
    db_session.add(remuneration)
    db_session.flush()

    result = crud.edit_remuneration(
        db_session,
        remuneration_id=100,
        remuneration_update=schemas.RemunerationUpdate(),
    )
    assert result == 404


def test_edit_remuneration_returns_303(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get(idx=1)
    db_session.add(remuneration)
    db_session.flush()

    result = crud.edit_remuneration(
        db_session,
        remuneration_id=remuneration.id,
        remuneration_update=schemas.RemunerationUpdate(remuneration_amount_jpy=25000),
    )
    assert result == 303


def test_edit_remuneration_no_changes_leaves_all_fields(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get(idx=1)
    db_session.add(remuneration)
    db_session.flush()
    original_fields = column_values(remuneration)

    crud.edit_remuneration(
        db_session,
        remuneration_id=remuneration.id,
        remuneration_update=schemas.RemunerationUpdate(),
    )
    db_session.expire_all()

    assert column_values(remuneration) == original_fields


def test_edit_remuneration_changes_remuneration_amount_jpy(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get(idx=1)
    db_session.add(remuneration)
    db_session.flush()

    crud.edit_remuneration(
        db_session,
        remuneration_id=remuneration.id,
        remuneration_update=schemas.RemunerationUpdate(remuneration_amount_jpy=25000),
    )
    assert remuneration.remuneration_amount_jpy == 25000


def test_edit_remuneration_leaves_remuneration_date(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get(idx=1, remuneration_date=date(2026, 5, 5))
    db_session.add(remuneration)
    db_session.flush()

    crud.edit_remuneration(
        db_session,
        remuneration_id=remuneration.id,
        remuneration_update=schemas.RemunerationUpdate(remuneration_amount_jpy=25000),
    )
    assert remuneration.remuneration_date == date(2026, 5, 5)


def test_edit_remuneration_changes_remuneration_source(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get(idx=1)
    db_session.add(remuneration)
    db_session.flush()

    crud.edit_remuneration(
        db_session,
        remuneration_id=remuneration.id,
        remuneration_update=schemas.RemunerationUpdate(
            remuneration_source=item_enums.RemunerationSource.JAPAN_POST
        ),
    )
    assert remuneration.remuneration_source == item_enums.RemunerationSource.JAPAN_POST


def test_edit_remuneration_multiple_changes(
    db_session: Session,
    item_factory: ItemFactory,
    remuneration_factory: RemunerationFactory,
) -> None:
    item = item_factory.get(idx=1)
    db_session.add(item)
    db_session.flush()
    remuneration = remuneration_factory.get(idx=1)
    db_session.add(remuneration)
    db_session.flush()
    remuneration_update = schemas.RemunerationUpdate(
        item_id=item.id,
        remuneration_amount_jpy=32000,
        remuneration_date=date(2026, 4, 2),
        remuneration_source=item_enums.RemunerationSource.EBAY,
    )

    crud.edit_remuneration(
        db_session, remuneration_id=remuneration.id, remuneration_update=remuneration_update
    )
    db_session.expire_all()

    assert column_values(remuneration) == remuneration_update.to_model_kwargs()


def test_edit_remuneration_changes_item_id_to_none(
    db_session: Session,
    item_factory: ItemFactory,
    remuneration_factory: RemunerationFactory,
) -> None:
    item = item_factory.get(idx=1)
    db_session.add(item)
    db_session.flush()
    remuneration = remuneration_factory.get(idx=1, item_id=item.id)
    db_session.add(remuneration)
    db_session.flush()

    crud.edit_remuneration(
        db_session,
        remuneration_id=remuneration.id,
        remuneration_update=schemas.RemunerationUpdate(item_id=None),
    )
    assert remuneration.item_id is None


def test_edit_remuneration_cleared_required_field_raises(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get(idx=1)
    db_session.add(remuneration)
    db_session.flush()

    with pytest.raises(ValueError, match='cannot be removed'):
        crud.edit_remuneration(
            db_session,
            remuneration_id=remuneration.id,
            remuneration_update=schemas.RemunerationUpdate(remuneration_amount_jpy=None),
        )


def test_edit_remuneration_cleared_required_field_leaves_remuneration_amount_jpy(
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get(idx=1, remuneration_amount_jpy=18000)
    db_session.add(remuneration)
    db_session.flush()

    with pytest.raises(ValueError, match='cannot be removed'):
        crud.edit_remuneration(
            db_session,
            remuneration_id=remuneration.id,
            remuneration_update=schemas.RemunerationUpdate(remuneration_amount_jpy=None),
        )
    assert remuneration.remuneration_amount_jpy == 18000


def test_create_expense_adds_one_row(
    db_session: Session,
    expense_create_factory: ExpenseCreateFactory,
) -> None:
    crud.create_expense(db_session, expense_create_factory.get())
    assert db_session.query(models.Expense).count() == 1


def test_create_expense_assigns_id(
    db_session: Session,
    expense_create_factory: ExpenseCreateFactory,
) -> None:
    db_expense = crud.create_expense(db_session, expense_create_factory.get())
    assert db_expense.id is not None


def test_create_expense_stores_given_values(
    db_session: Session,
    expense_create_factory: ExpenseCreateFactory,
) -> None:
    expense = expense_create_factory.get(
        order_item='Toploaders',
        order_type=item_enums.ExpenseVariant.PACKAGING,
        volume=3,
        cost_jpy=3200,
        expense_date=date(2026, 4, 2),
        expense_location=item_enums.ExpenseSource.AMAZON,
    )
    db_expense = crud.create_expense(db_session, expense)
    db_session.expire_all()

    assert column_values(db_expense) == expense.to_model_kwargs()


def test_get_expense_returns_correct_expense(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expenses = [expense_factory.get(idx=i) for i in (1, 2)]
    db_session.add_all(expenses)
    db_session.flush()

    result = crud.get_expense(db_session, expenses[-1].id)
    assert result is not None
    assert result.id == expenses[-1].id


def test_get_expense_no_expense(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get(idx=1)
    db_session.add(expense)
    db_session.flush()

    assert crud.get_expense(db_session, expense.id + 1) is None


def test_get_newest_expenses_returns_in_descending_date_order(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense_dates = [date(2026, 1, 1), date(2026, 3, 1), date(2026, 2, 1)]
    expenses = [
        expense_factory.get(idx=i, expense_date=d) for i, d in enumerate(expense_dates, start=1)
    ]
    db_session.add_all(expenses)
    db_session.flush()

    result = crud.get_newest_expenses(db_session)
    assert [e.expense_date for e in result] == sorted(expense_dates, reverse=True)


def test_get_newest_expenses_orders_same_date_by_id(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expenses = [expense_factory.get(idx=i) for i in (2, 3, 1)]
    db_session.add_all(expenses)
    db_session.flush()

    result = crud.get_newest_expenses(db_session)
    assert [e.id for e in result] == [3, 2, 1]


def test_get_newest_expenses_skip(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense_dates = [date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)]
    expenses = [
        expense_factory.get(idx=i, expense_date=d) for i, d in enumerate(expense_dates, start=1)
    ]
    db_session.add_all(expenses)
    db_session.flush()

    result = crud.get_newest_expenses(db_session, skip=1)
    assert [e.expense_date for e in result] == [date(2026, 2, 1), date(2026, 1, 1)]


def test_get_newest_expenses_limit(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense_dates = [date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)]
    expenses = [
        expense_factory.get(idx=i, expense_date=d) for i, d in enumerate(expense_dates, start=1)
    ]
    db_session.add_all(expenses)
    db_session.flush()

    result = crud.get_newest_expenses(db_session, limit=1)
    assert [e.expense_date for e in result] == [date(2026, 3, 1)]


def test_get_total_number_of_expenses(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expenses = [expense_factory.get(idx=i) for i in (1, 2)]
    db_session.add_all(expenses)
    db_session.flush()

    assert crud.get_total_number_of_expenses(db_session) == len(expenses)


def test_delete_expense_by_id_returns_true(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get(idx=1)
    db_session.add(expense)
    db_session.flush()

    assert crud.delete_expense_by_id(db_session, expense.id) is True


def test_delete_expense_by_id_removes_expense(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get(idx=1)
    db_session.add(expense)
    db_session.flush()

    crud.delete_expense_by_id(db_session, expense.id)
    assert crud.get_expense(db_session, expense.id) is None


def test_delete_expense_by_id_leaves_other_expense(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expenses = [expense_factory.get(idx=i) for i in (1, 2)]
    db_session.add_all(expenses)
    db_session.flush()

    crud.delete_expense_by_id(db_session, expenses[-1].id)
    assert crud.get_expense(db_session, expenses[0].id) is not None


def test_delete_expense_by_id_no_expense_returns_false(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get(idx=1)
    db_session.add(expense)
    db_session.flush()

    assert crud.delete_expense_by_id(db_session, expense.id + 1) is False


def test_delete_expense_by_id_no_expense_leaves_existing_expense(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get(idx=1)
    db_session.add(expense)
    db_session.flush()

    crud.delete_expense_by_id(db_session, expense.id + 1)
    assert crud.get_expense(db_session, expense.id) is not None


def test_edit_expense_no_expense_found(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get(idx=1)
    db_session.add(expense)
    db_session.flush()

    result = crud.edit_expense(
        db_session,
        expense_id=100,
        expense_update=schemas.ExpenseUpdate(),
    )
    assert result == 404


def test_edit_expense_returns_303(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get(idx=1)
    db_session.add(expense)
    db_session.flush()

    result = crud.edit_expense(
        db_session,
        expense_id=expense.id,
        expense_update=schemas.ExpenseUpdate(cost_jpy=2500),
    )
    assert result == 303


def test_edit_expense_no_changes_leaves_all_fields(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get(idx=1)
    db_session.add(expense)
    db_session.flush()
    original_fields = column_values(expense)

    crud.edit_expense(
        db_session,
        expense_id=expense.id,
        expense_update=schemas.ExpenseUpdate(),
    )
    db_session.expire_all()

    assert column_values(expense) == original_fields


def test_edit_expense_changes_cost_jpy(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get(idx=1)
    db_session.add(expense)
    db_session.flush()

    crud.edit_expense(
        db_session,
        expense_id=expense.id,
        expense_update=schemas.ExpenseUpdate(cost_jpy=2500),
    )
    assert expense.cost_jpy == 2500


def test_edit_expense_leaves_expense_date(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get(idx=1, expense_date=date(2026, 5, 5))
    db_session.add(expense)
    db_session.flush()

    crud.edit_expense(
        db_session,
        expense_id=expense.id,
        expense_update=schemas.ExpenseUpdate(cost_jpy=2500),
    )
    assert expense.expense_date == date(2026, 5, 5)


def test_edit_expense_changes_order_type(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get(idx=1)
    db_session.add(expense)
    db_session.flush()

    crud.edit_expense(
        db_session,
        expense_id=expense.id,
        expense_update=schemas.ExpenseUpdate(order_type=item_enums.ExpenseVariant.PACKAGING),
    )
    assert expense.order_type == item_enums.ExpenseVariant.PACKAGING


def test_edit_expense_changes_expense_location(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get(idx=1)
    db_session.add(expense)
    db_session.flush()

    crud.edit_expense(
        db_session,
        expense_id=expense.id,
        expense_update=schemas.ExpenseUpdate(
            expense_location=item_enums.ExpenseSource.AMAZON,
        ),
    )
    assert expense.expense_location == item_enums.ExpenseSource.AMAZON


def test_edit_expense_multiple_changes(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get(idx=1)
    db_session.add(expense)
    db_session.flush()
    expense_update = schemas.ExpenseUpdate(
        order_item='Toploaders',
        order_type=item_enums.ExpenseVariant.PACKAGING,
        volume=3,
        cost_jpy=3200,
        expense_date=date(2026, 4, 2),
        expense_location=item_enums.ExpenseSource.AMAZON,
    )

    crud.edit_expense(db_session, expense_id=expense.id, expense_update=expense_update)
    db_session.expire_all()

    assert column_values(expense) == expense_update.to_model_kwargs()


def test_edit_expense_cleared_required_field_raises(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get(idx=1)
    db_session.add(expense)
    db_session.flush()

    with pytest.raises(ValueError, match='cannot be removed'):
        crud.edit_expense(
            db_session,
            expense_id=expense.id,
            expense_update=schemas.ExpenseUpdate(cost_jpy=None),
        )


def test_edit_expense_cleared_required_field_leaves_cost_jpy(
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get(idx=1, cost_jpy=1800)
    db_session.add(expense)
    db_session.flush()

    with pytest.raises(ValueError, match='cannot be removed'):
        crud.edit_expense(
            db_session,
            expense_id=expense.id,
            expense_update=schemas.ExpenseUpdate(cost_jpy=None),
        )
    assert expense.cost_jpy == 1800


def test_create_item_resub_without_grade_rejected(
    db_session: Session,
    item_create_factory: ItemCreateFactory,
) -> None:
    item = item_create_factory.get(intent=item_enums.Intent.RESUB)
    with pytest.raises(ValueError, match='can only have an intent of RESUB if it has a grade'):
        crud.create_item(db_session, item)

    assert db_session.query(models.Item).count() == 0


def test_edit_item_changes_intent_to_resub(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.GRADE,
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
    )
    update = schemas.ItemUpdate(intent=item_enums.Intent.RESUB)
    result = crud.edit_item(db_session, item.id, update)

    assert result == 303
    db_session.refresh(item)
    assert item.intent == item_enums.Intent.RESUB


def test_edit_item_to_resub_without_grade_rejected(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(idx=1, intent=item_enums.Intent.GRADE)
    db_session.add(item)
    db_session.flush()

    update = schemas.ItemUpdate(intent=item_enums.Intent.RESUB)
    with pytest.raises(ValueError, match='to RESUB because it does not have a grade'):
        crud.edit_item(db_session, item.id, update)

    db_session.refresh(item)
    assert item.intent == item_enums.Intent.GRADE


@pytest.mark.parametrize(
    'intent',
    [
        pytest.param(item_enums.Intent.RESUB, id='resub'),
        pytest.param(item_enums.Intent.SELL, id='sell'),
    ],
)
def test_create_submission_non_grade_intent_rejected(
    db_session: Session,
    item_factory: ItemFactory,
    intent: item_enums.Intent,
) -> None:
    item = item_factory.get(idx=1, intent=intent, **purchase_grading(9.0))
    db_session.add(item)
    db_session.flush()

    submission_summary = schemas.SubmissionCreate(
        submission_number=1,
        submission_company=item_enums.GradingCompany.PSA,
    )
    with pytest.raises(
        ValueError,
        match=f'required to be set to GRADE, but is currently set to {intent.name}',
    ):
        crud.create_submission(db_session, submission_summary, [item.id])

    assert crud.get_max_sub_number(db_session) == 0
    db_session.refresh(item)
    assert item.status == item_enums.Status.STORAGE


def test_edit_item_submitted_item_to_resub_rejected(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        status=item_enums.Status.SUBMITTED,
        intent=item_enums.Intent.GRADE,
        **purchase_grading(9.0),
    )
    update = schemas.ItemUpdate(intent=item_enums.Intent.RESUB)
    with pytest.raises(
        ValueError,
        match='Cannot update item with status of SUBMITTED to have intent of RESUB',
    ):
        crud.edit_item(db_session, item.id, update)

    db_session.refresh(item)
    assert item.intent == item_enums.Intent.GRADE


def test_edit_grading_record_set_cracked_on_resub_item_without_confirmation_rejected(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.RESUB,
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
    )
    record = item.submissions[0]
    update = schemas.GradingRecordUpdate(is_cracked=True)
    with pytest.raises(ValueError, match='has an intent of RESUB, so removing its grade must be'):
        crud.edit_grading_record(db_session, record.id, update)

    db_session.refresh(record)
    db_session.refresh(item)
    assert record.is_cracked is False
    assert item.intent == item_enums.Intent.RESUB


def test_edit_grading_record_set_cracked_on_resub_item_changes_intent(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.RESUB,
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
    )
    update = schemas.GradingRecordUpdate(is_cracked=True)
    crud.edit_grading_record(
        db_session,
        item.submissions[0].id,
        update,
        confirm_resub_removal=True,
    )

    db_session.refresh(item)
    assert item.intent == item_enums.Intent.TBD


def test_edit_grading_record_set_cracked_on_resub_item_changes_is_cracked(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.RESUB,
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
    )
    record = item.submissions[0]
    update = schemas.GradingRecordUpdate(is_cracked=True)
    crud.edit_grading_record(db_session, record.id, update, confirm_resub_removal=True)

    db_session.refresh(record)
    assert record.is_cracked is True


def test_edit_grading_record_already_cracked_on_resub_item_leaves_intent(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.RESUB,
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
        is_cracked_flags=[True],
    )
    update = schemas.GradingRecordUpdate(is_cracked=True, cert=54321)
    crud.edit_grading_record(db_session, item.submissions[0].id, update)

    db_session.refresh(item)
    assert item.intent == item_enums.Intent.RESUB


def test_delete_grading_record_resub_item_without_confirmation_rejected(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.RESUB,
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
    )
    record_id = item.submissions[0].id
    with pytest.raises(ValueError, match='has an intent of RESUB, so removing its grade must be'):
        crud.delete_grading_record_by_id(db_session, record_id)

    assert crud.get_grading_record(db_session, record_id) is not None
    db_session.refresh(item)
    assert item.intent == item_enums.Intent.RESUB


def test_delete_grading_record_resub_item_changes_intent(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.RESUB,
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
    )
    crud.delete_grading_record_by_id(
        db_session,
        item.submissions[0].id,
        confirm_resub_removal=True,
    )

    db_session.refresh(item)
    assert item.intent == item_enums.Intent.TBD


def test_delete_grading_record_resub_item_with_confirmation_deletes_record(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.RESUB,
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
    )
    record_id = item.submissions[0].id
    crud.delete_grading_record_by_id(db_session, record_id, confirm_resub_removal=True)

    assert crud.get_grading_record(db_session, record_id) is None


@pytest.mark.parametrize(
    'update',
    [
        pytest.param(schemas.ItemUpdate(**purchase_grading(None)), id='clears_purchase_grade'),
        pytest.param(
            schemas.ItemUpdate(cracked_from_purchase=True),
            id='sets_cracked_from_purchase',
        ),
    ],
)
def test_edit_item_remove_resub_purchase_grade_without_confirmation_rejected(
    db_session: Session,
    item_factory: ItemFactory,
    update: schemas.ItemUpdate,
) -> None:
    item = item_factory.get(idx=1, intent=item_enums.Intent.RESUB, **purchase_grading(9.0))
    db_session.add(item)
    db_session.flush()

    with pytest.raises(ValueError, match='has an intent of RESUB, so removing its grade must be'):
        crud.edit_item(db_session, item.id, update)

    db_session.refresh(item)
    assert item.intent == item_enums.Intent.RESUB
    assert item.purchase_grade == 9.0
    assert item.cracked_from_purchase is False


@pytest.mark.parametrize(
    'update',
    [
        pytest.param(schemas.ItemUpdate(**purchase_grading(None)), id='clears_purchase_grade'),
        pytest.param(
            schemas.ItemUpdate(cracked_from_purchase=True),
            id='sets_cracked_from_purchase',
        ),
    ],
)
def test_edit_item_remove_resub_purchase_grade_changes_intent(
    db_session: Session,
    item_factory: ItemFactory,
    update: schemas.ItemUpdate,
) -> None:
    item = item_factory.get(idx=1, intent=item_enums.Intent.RESUB, **purchase_grading(9.0))
    db_session.add(item)
    db_session.flush()

    crud.edit_item(db_session, item.id, update, confirm_resub_removal=True)

    db_session.refresh(item)
    assert item.intent == item_enums.Intent.TBD


def test_edit_item_clear_resub_purchase_grade_with_confirmation_changes_purchase_grade(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(idx=1, intent=item_enums.Intent.RESUB, **purchase_grading(9.0))
    db_session.add(item)
    db_session.flush()

    update = schemas.ItemUpdate(**purchase_grading(None))
    crud.edit_item(db_session, item.id, update, confirm_resub_removal=True)

    db_session.refresh(item)
    assert item.purchase_grade is None


def test_edit_item_clear_resub_purchase_grade_with_new_intent_needs_no_confirmation(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(idx=1, intent=item_enums.Intent.RESUB, **purchase_grading(9.0))
    db_session.add(item)
    db_session.flush()

    update = schemas.ItemUpdate(**purchase_grading(None), intent=item_enums.Intent.SELL)
    crud.edit_item(db_session, item.id, update)

    db_session.refresh(item)
    assert item.intent == item_enums.Intent.SELL


def test_edit_item_clear_purchase_grade_on_resub_item_with_submissions_leaves_intent(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.RESUB,
        **purchase_grading(8.0),
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
    )
    update = schemas.ItemUpdate(**purchase_grading(None))
    crud.edit_item(db_session, item.id, update)

    db_session.refresh(item)
    assert item.intent == item_enums.Intent.RESUB


def test_edit_grading_record_set_cracked_on_older_record_of_resub_item_leaves_intent(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.RESUB,
        grading_record_ids=[1, 2],
        submission_ids=[1, 2],
        submission_numbers=[1, 2],
        grading_fees=[1000, 1000],
        grades=[8.0, 9.0],
        certs=[11111, 22222],
    )
    older_record = next(r for r in item.submissions if r.submission_number == 1)
    update = schemas.GradingRecordUpdate(is_cracked=True)
    crud.edit_grading_record(db_session, older_record.id, update)

    db_session.refresh(item)
    assert item.intent == item_enums.Intent.RESUB


def test_delete_older_grading_record_of_resub_item_leaves_intent(
    db_session: Session,
    item_with_submissions_factory: Callable[..., models.Item],
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.RESUB,
        grading_record_ids=[1, 2],
        submission_ids=[1, 2],
        submission_numbers=[1, 2],
        grading_fees=[1000, 1000],
        grades=[8.0, 9.0],
        certs=[11111, 22222],
    )
    older_record = next(r for r in item.submissions if r.submission_number == 1)
    crud.delete_grading_record_by_id(db_session, older_record.id)

    db_session.refresh(item)
    assert item.intent == item_enums.Intent.RESUB


def test_search_for_items_selling_platform(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    listed_items = [
        item_factory.get(
            idx=i,
            status=item_enums.Status.LISTED,
            list_price=10.0,
            list_type=item_enums.ListingType.FIXED,
            list_date=date(2025, 6, 1),
            selling_platform=platform,
        )
        for i, platform in enumerate(
            [item_enums.SellingPlatform.EBAY, item_enums.SellingPlatform.FANATICS],
            start=1,
        )
    ]
    unlisted = item_factory.get(idx=3)
    db_session.add_all([*listed_items, unlisted])
    db_session.flush()

    search_params = schemas.ItemSearch(selling_platform=item_enums.SellingPlatform.EBAY)
    result = crud.search_for_items(db_session, search_params)
    assert [item.id for item in result] == [1]


def test_edit_item_listed_to_storage_without_clearing_selling_platform_rejected(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(
        idx=1,
        status=item_enums.Status.LISTED,
        list_price=10.0,
        list_type=item_enums.ListingType.FIXED,
        list_date=date(2025, 6, 1),
        selling_platform=item_enums.SellingPlatform.EBAY,
    )
    db_session.add(item)
    db_session.flush()

    update = schemas.ItemUpdate(
        status=item_enums.Status.STORAGE,
        list_price=None,
        list_date=None,
        list_type=item_enums.ListingType.NO_LIST,
    )
    with pytest.raises(ValueError, match=r"to be null: \['selling_platform'\]"):
        crud.edit_item(db_session, item.id, update)

    db_session.refresh(item)
    assert item.status == item_enums.Status.LISTED


def test_edit_item_changing_to_jpy_platform_without_changing_rate_rejected(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = closed_item(item_factory)
    db_session.add(item)
    db_session.flush()

    update = schemas.ItemUpdate(selling_platform=item_enums.SellingPlatform.MERCARI)
    with pytest.raises(ValueError, match='Items sold in JPY must have an exchange rate of 1'):
        crud.edit_item(db_session, item.id, update)

    db_session.refresh(item)
    assert item.selling_platform == item_enums.SellingPlatform.EBAY
