from collections.abc import Callable

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from src import (
    crud,
    item_enums,
)
from src.item_enums import Intent, Route
from src.models import (
    GradingRecord,
    Item,
)

from .conftest import ItemFactory


def test_total_grading_fees(
    db_session: Session,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item_with_submissions = item_with_submissions_factory(
        grading_record_ids=[1, 2, 3],
        submission_ids=[1, 2, 3],
        submission_numbers=[1, 2, 3],
        grading_fees=[10, 20, 30],
        grades=[1, 1, 1],
        certs=[1, 2, 3],
        is_cracked_flags=[True, True, False],
    )
    expected_total = 60
    # Python side
    assert item_with_submissions.total_grading_fees == expected_total
    # DB side
    db_item = crud.get_item(db=db_session, item_id=item_with_submissions.id)
    assert db_item is not None
    assert db_item.total_grading_fees == expected_total
    # SQL expression side
    sql_total = db_session.execute(
        select(Item.total_grading_fees).where(Item.id == item_with_submissions.id),
    ).scalar()
    assert sql_total == expected_total


def test_total_grading_fees_no_submissions(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(purchase_price=1000, import_fee=100)
    db_session.add(item)
    db_session.commit()
    # Python side
    assert item.total_grading_fees == 0
    # SQL expression side
    sql_total = db_session.execute(
        select(Item.total_grading_fees).where(Item.id == item.id),
    ).scalar()
    assert sql_total == 0
    sql_total_cost = db_session.execute(
        select(Item.total_cost).where(Item.id == item.id),
    ).scalar()
    assert sql_total_cost == 1100
    matched_ids = db_session.execute(select(Item.id).where(Item.total_cost >= 0)).scalars().all()
    assert item.id in matched_ids


def test_total_grading_fees_all_fees_null(
    db_session: Session,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory(purchase_price=1000, import_fee=100)
    # Python side
    assert item.total_grading_fees == 0
    # SQL expression side: SUM of only-NULL fees must coalesce to 0, not NULL
    sql_total = db_session.execute(
        select(Item.total_grading_fees).where(Item.id == item.id),
    ).scalar()
    assert sql_total == 0
    sql_total_cost = db_session.execute(
        select(Item.total_cost).where(Item.id == item.id),
    ).scalar()
    assert sql_total_cost == 1100


def test_total_cost(
    db_session: Session,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item_with_submissions = item_with_submissions_factory(
        grading_record_ids=[1, 2],
        submission_ids=[1, 2],
        submission_numbers=[1, 2],
        grading_fees=[10, 20],
        grades=[1, 1],
        certs=[1, 2],
        is_cracked_flags=[True, False],
        purchase_price=1000,
        import_fee=100,
    )
    expected_total = 1130
    # Python side
    assert item_with_submissions.total_cost == expected_total
    # DB side
    db_item = crud.get_item(db=db_session, item_id=item_with_submissions.id)
    assert db_item is not None
    assert db_item.total_cost == expected_total


@pytest.mark.parametrize(
    ('object_variant', 'expected'),
    [
        pytest.param(item_enums.ObjectVariant.STANDARD, 1000, id='standard'),
        pytest.param(item_enums.ObjectVariant.GROUP_PURCHASE, 1000, id='group_purchase'),
        pytest.param(item_enums.ObjectVariant.FROM_GROUP, 0, id='from_group_excluded'),
    ],
)
def test_purchase_price_for_totals(
    db_session: Session,
    item_factory: ItemFactory,
    object_variant: item_enums.ObjectVariant,
    expected: int,
) -> None:
    item = item_factory.get(purchase_price=1000, object_variant=object_variant)
    db_session.add(item)
    db_session.flush()
    # Python side
    assert item.purchase_price_for_totals == expected
    # SQL expression side
    sql_value = db_session.execute(
        select(Item.purchase_price_for_totals).where(Item.id == item.id),
    ).scalar()
    assert sql_value == expected


@pytest.mark.parametrize(
    ('object_variant', 'expected'),
    [
        pytest.param(item_enums.ObjectVariant.STANDARD, 1130, id='standard'),
        pytest.param(item_enums.ObjectVariant.GROUP_PURCHASE, 1130, id='group_purchase'),
        pytest.param(item_enums.ObjectVariant.FROM_GROUP, 130, id='from_group_excluded'),
    ],
)
def test_total_cost_for_totals(
    db_session: Session,
    item_with_submissions_factory: Callable[..., Item],
    object_variant: item_enums.ObjectVariant,
    expected: int,
) -> None:
    item = item_with_submissions_factory(
        purchase_price=1000,
        import_fee=100,
        grading_fees=[30],
        object_variant=object_variant,
    )
    # Python side
    assert item.total_cost_for_totals == expected
    # SQL expression side
    sql_value = db_session.execute(
        select(Item.total_cost_for_totals).where(Item.id == item.id),
    ).scalar()
    assert sql_value == expected


@pytest.mark.parametrize(
    ('intent', 'purchase_grade', 'has_grading_record', 'expected'),
    [
        pytest.param(Intent.KEEP, None, False, Route.RAW_KEEP, id='raw_keep'),
        pytest.param(Intent.SELL, None, False, Route.RAW_SELL, id='raw_sell'),
        pytest.param(Intent.TBD, None, False, Route.RAW_SELL, id='raw_tbd'),
        pytest.param(Intent.KEEP, None, True, Route.SUBMIT_KEEP, id='raw_with_record_keep'),
        pytest.param(Intent.SELL, None, True, Route.SUBMIT_SELL, id='raw_with_record_sell'),
        pytest.param(Intent.GRADE, None, True, Route.SUBMIT_SELL, id='raw_with_record_grade'),
        pytest.param(Intent.GRADE, None, False, Route.SUBMIT_SELL, id='raw_grade_without_record'),
        pytest.param(Intent.KEEP, 9, False, Route.GRADED_KEEP, id='graded_keep'),
        pytest.param(Intent.SELL, 9, False, Route.GRADED_SELL, id='graded_sell'),
        pytest.param(Intent.KEEP, 9, True, Route.GRADED_KEEP, id='graded_with_record_keep'),
        pytest.param(Intent.GRADE, 9, True, Route.GRADED_SELL, id='graded_with_record_grade'),
    ],
)
def test_route(
    db_session: Session,
    item_factory: ItemFactory,
    item_with_submissions_factory: Callable[..., Item],
    intent: Intent,
    purchase_grade: float | None,
    has_grading_record: bool,
    expected: Route,
) -> None:
    if has_grading_record:
        item = item_with_submissions_factory(intent=intent, purchase_grade=purchase_grade)
    else:
        item = item_factory.get(intent=intent, purchase_grade=purchase_grade)
        db_session.add(item)
        db_session.flush()

    # Python side
    assert item.route == expected
    # SQL expression side
    assert db_session.scalar(select(Item.route).where(Item.id == item.id)) == expected


def test_grading_company_no_submission_no_crack(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(
        purchase_grading_company=item_enums.GradingCompany.BGS,
        purchase_grade=1,
        purchase_cert=1,
        cracked_from_purchase=False,
    )
    expected_grading_company = item_enums.GradingCompany.BGS
    # Python side
    assert item.grading_company == expected_grading_company
    # DB side
    db_session.add(item)
    db_session.commit()
    db_item = crud.get_item(db=db_session, item_id=item.id)
    assert db_item is not None
    assert db_item.grading_company == expected_grading_company


def test_grading_company_no_submission_cracked_from_purchase(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(
        purchase_grading_company=item_enums.GradingCompany.BGS,
        purchase_grade=1,
        purchase_cert=1,
        cracked_from_purchase=True,
    )
    expected_grading_company = item_enums.GradingCompany.RAW
    # Python side
    assert item.grading_company == expected_grading_company
    # DB side
    db_session.add(item)
    db_session.commit()
    db_item = crud.get_item(db=db_session, item_id=item.id)
    assert db_item is not None
    assert db_item.grading_company == expected_grading_company


def test_grading_company_latest_sub_cracked(
    db_session: Session,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item_with_submissions = item_with_submissions_factory(
        grading_record_ids=[1],
        submission_numbers=[1],
        grading_fees=[10],
        grades=[1],
        certs=[1],
        is_cracked_flags=[True],
        submission_companies=[item_enums.GradingCompany.BGS],
    )
    expected_grading_company = item_enums.GradingCompany.RAW
    # Python side
    assert item_with_submissions.grading_company == expected_grading_company
    # DB side
    db_item = crud.get_item(db=db_session, item_id=item_with_submissions.id)
    assert db_item is not None
    assert db_item.grading_company == expected_grading_company


def test_grading_company_latest_sub_not_cracked(
    db_session: Session,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item_with_submissions = item_with_submissions_factory(
        grading_record_ids=[1],
        submission_numbers=[1],
        grading_fees=[10],
        grades=[1],
        certs=[1],
        is_cracked_flags=[False],
        submission_companies=[item_enums.GradingCompany.BGS],
    )
    expected_grading_company = item_enums.GradingCompany.BGS
    # Python side
    assert item_with_submissions.grading_company == expected_grading_company
    # DB side
    db_item = crud.get_item(db=db_session, item_id=item_with_submissions.id)
    assert db_item is not None
    assert db_item.grading_company == expected_grading_company


def test_grade_no_submission_no_crack(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(
        purchase_grading_company=item_enums.GradingCompany.PSA,
        purchase_grade=5,
        purchase_cert=1,
        cracked_from_purchase=False,
    )
    expected_grade = 5
    # Python side
    assert item.grade == expected_grade
    # DB side
    db_session.add(item)
    db_session.commit()
    db_item = crud.get_item(db=db_session, item_id=item.id)
    assert db_item is not None
    assert db_item.grade == expected_grade
    # SQL expression side
    sql_grade = db_session.execute(
        select(Item.grade).where(Item.id == item.id),
    ).scalar()
    assert sql_grade == expected_grade


def test_grade_no_submission_cracked_from_purchase(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(
        purchase_grading_company=item_enums.GradingCompany.PSA,
        purchase_grade=5,
        purchase_cert=1,
        cracked_from_purchase=True,
    )
    expected_grade = None
    # Python side
    assert item.grade == expected_grade
    # DB side
    db_session.add(item)
    db_session.commit()
    db_item = crud.get_item(db=db_session, item_id=item.id)
    assert db_item is not None
    assert db_item.grade == expected_grade
    # SQL expression side
    sql_grade = db_session.execute(
        select(Item.grade).where(Item.id == item.id),
    ).scalar()
    assert sql_grade == expected_grade


def test_grade_latest_sub_cracked(
    db_session: Session,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item_with_submissions = item_with_submissions_factory(
        grading_record_ids=[1],
        submission_numbers=[1],
        grading_fees=[10],
        grades=[5],
        certs=[1],
        is_cracked_flags=[True],
        submission_companies=[item_enums.GradingCompany.BGS],
    )
    expected_grade = None
    # Python side
    assert item_with_submissions.grade == expected_grade
    # DB side
    db_item = crud.get_item(db=db_session, item_id=item_with_submissions.id)
    assert db_item is not None
    assert db_item.grade == expected_grade
    # SQL expression side
    sql_grade = db_session.execute(
        select(Item.grade).where(Item.id == item_with_submissions.id),
    ).scalar()
    assert sql_grade == expected_grade


def test_grade_latest_sub_not_cracked(
    db_session: Session,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item_with_submissions = item_with_submissions_factory(
        grading_record_ids=[1],
        submission_numbers=[1],
        grading_fees=[10],
        grades=[5],
        certs=[1],
        is_cracked_flags=[False],
        submission_companies=[item_enums.GradingCompany.BGS],
    )
    expected_grade = 5
    # Python side
    assert item_with_submissions.grade == expected_grade
    # DB side
    db_item = crud.get_item(db=db_session, item_id=item_with_submissions.id)
    assert db_item is not None
    assert db_item.grade == expected_grade
    # SQL expression side
    sql_grade = db_session.execute(
        select(Item.grade).where(Item.id == item_with_submissions.id),
    ).scalar()
    assert sql_grade == expected_grade


def test_grade_submitted_not_yet_graded(
    db_session: Session,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item_with_submissions = item_with_submissions_factory(
        grading_record_ids=[1],
        submission_numbers=[1],
        grading_fees=[10],
        is_cracked_flags=[False],
        purchase_grade=5,
        purchase_cert=123,
    )
    # Python side
    assert item_with_submissions.grade is None
    # SQL expression side: a pending (NULL) grade must not fall back to purchase_grade
    sql_grade = db_session.execute(
        select(Item.grade).where(Item.id == item_with_submissions.id),
    ).scalar()
    assert sql_grade is None
    matched_ids = db_session.execute(select(Item.id).where(Item.grade == 5)).scalars().all()
    assert item_with_submissions.id not in matched_ids


def test_cert_no_submission_no_crack(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(
        purchase_grading_company=item_enums.GradingCompany.PSA,
        purchase_grade=1,
        purchase_cert=123,
        cracked_from_purchase=False,
    )
    expected_cert = 123
    # Python side
    assert item.cert == expected_cert
    # DB side
    db_session.add(item)
    db_session.commit()
    db_item = crud.get_item(db=db_session, item_id=item.id)
    assert db_item is not None
    assert db_item.cert == expected_cert
    # SQL expression side
    sql_cert = db_session.execute(
        select(Item.cert).where(Item.id == item.id),
    ).scalar()
    assert sql_cert == expected_cert


def test_cert_no_submission_cracked_from_purchase(
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(
        purchase_grading_company=item_enums.GradingCompany.PSA,
        purchase_grade=1,
        purchase_cert=123,
        cracked_from_purchase=True,
    )
    expected_cert = None
    # Python side
    assert item.cert == expected_cert
    # DB side
    db_session.add(item)
    db_session.commit()
    db_item = crud.get_item(db=db_session, item_id=item.id)
    assert db_item is not None
    assert db_item.cert == expected_cert
    # SQL expression side
    sql_cert = db_session.execute(
        select(Item.cert).where(Item.id == item.id),
    ).scalar()
    assert sql_cert == expected_cert


def test_cert_latest_sub_cracked(
    db_session: Session,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item_with_submissions = item_with_submissions_factory(
        grading_record_ids=[1],
        submission_numbers=[1],
        grading_fees=[10],
        grades=[1],
        certs=[123],
        is_cracked_flags=[True],
        submission_companies=[item_enums.GradingCompany.BGS],
    )
    expected_cert = None
    # Python side
    assert item_with_submissions.cert == expected_cert
    # DB side
    db_item = crud.get_item(db=db_session, item_id=item_with_submissions.id)
    assert db_item is not None
    assert db_item.cert == expected_cert
    # SQL expression side
    sql_cert = db_session.execute(
        select(Item.cert).where(Item.id == item_with_submissions.id),
    ).scalar()
    assert sql_cert == expected_cert


def test_cert_latest_sub_not_cracked(
    db_session: Session,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item_with_submissions = item_with_submissions_factory(
        grading_record_ids=[1],
        submission_numbers=[1],
        grading_fees=[10],
        grades=[1],
        certs=[123],
        is_cracked_flags=[False],
        submission_companies=[item_enums.GradingCompany.BGS],
    )
    expected_cert = 123
    # Python side
    assert item_with_submissions.cert == expected_cert
    # DB side
    db_item = crud.get_item(db=db_session, item_id=item_with_submissions.id)
    assert db_item is not None
    assert db_item.cert == expected_cert
    # SQL expression side
    sql_cert = db_session.execute(
        select(Item.cert).where(Item.id == item_with_submissions.id),
    ).scalar()
    assert sql_cert == expected_cert


def test_cert_submitted_not_yet_graded(
    db_session: Session,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item_with_submissions = item_with_submissions_factory(
        grading_record_ids=[1],
        submission_numbers=[1],
        grading_fees=[10],
        is_cracked_flags=[False],
        purchase_grade=5,
        purchase_cert=123,
    )
    # Python side
    assert item_with_submissions.cert is None
    # SQL expression side: a pending (NULL) cert must not fall back to purchase_cert
    sql_cert = db_session.execute(
        select(Item.cert).where(Item.id == item_with_submissions.id),
    ).scalar()
    assert sql_cert is None
    matched_ids = db_session.execute(select(Item.id).where(Item.cert == 123)).scalars().all()
    assert item_with_submissions.id not in matched_ids


@pytest.mark.parametrize(
    ('shipping', 'sale_fee', 'expected_total'),
    [
        pytest.param(None, None, None, id='no_fees'),
        pytest.param(None, 8.7, None, id='no_shipping'),
        pytest.param(5.5, None, None, id='no_sale_fee'),
        pytest.param(5.5, 8.7, 14.2, id='with_fees'),
    ],
)
def test_total_fees(
    db_session: Session,
    item_factory: ItemFactory,
    shipping: float | None,
    sale_fee: float | None,
    expected_total: float | None,
) -> None:
    item = item_factory.get(shipping=shipping, sale_fee=sale_fee)
    # Python side
    assert item.total_fees == expected_total
    # DB side
    db_session.add(item)
    db_session.commit()
    db_item = crud.get_item(db=db_session, item_id=item.id)
    assert db_item is not None
    assert db_item.total_fees == expected_total


@pytest.mark.parametrize(
    ('sale_total', 'shipping', 'sale_fee', 'expected_return'),
    [
        pytest.param(None, None, None, None, id='no_fees'),
        pytest.param(None, 5.34, 8.66, None, id='no_sale_total'),
        pytest.param(11.23, None, 8.66, None, id='no_total_fee'),
        pytest.param(15.31, 5.54, 8.66, 1.11, id='net_positive'),
        pytest.param(10.35, 5.54, 8.66, -3.85, id='net_negative'),
    ],
)
def test_sale_return(
    db_session: Session,
    item_factory: ItemFactory,
    sale_total: float | None,
    shipping: float | None,
    sale_fee: float | None,
    expected_return: float | None,
) -> None:
    item = item_factory.get(sale_total=sale_total, shipping=shipping, sale_fee=sale_fee)
    # Python side
    assert item.sale_return == expected_return
    # DB side
    db_session.add(item)
    db_session.commit()
    db_item = crud.get_item(db=db_session, item_id=item.id)
    assert db_item is not None
    assert db_item.sale_return == expected_return


@pytest.mark.parametrize(
    ('sale_total', 'shipping', 'sale_fee', 'jpy_exchange_rate', 'expected_return'),
    [
        pytest.param(None, None, None, None, None, id='no_fees'),
        pytest.param(9.64, 3.21, None, 140.55, None, id='no_sale_return'),
        pytest.param(9.64, 3.21, 2.87, None, None, id='no_exchange_rate'),
        pytest.param(9.64, 3.21, 2.87, 140.55, 500, id='net_positive'),
        pytest.param(5.49, 3.27, 2.99, 140.55, -108, id='net_negative'),
        pytest.param(5500.0, 230.0, 550.0, 1.0, 4720, id='jpy_sale'),
    ],
)
def test_return_jpy(
    db_session: Session,
    item_factory: ItemFactory,
    sale_total: float | None,
    shipping: float | None,
    sale_fee: float | None,
    jpy_exchange_rate: float | None,
    expected_return: int | None,
) -> None:
    item = item_factory.get(
        sale_total=sale_total,
        shipping=shipping,
        sale_fee=sale_fee,
        jpy_exchange_rate=jpy_exchange_rate,
    )
    # Python side
    assert item.return_jpy == expected_return
    # DB side
    db_session.add(item)
    db_session.commit()
    db_item = crud.get_item(db=db_session, item_id=item.id)
    assert db_item is not None
    assert db_item.return_jpy == expected_return


@pytest.mark.parametrize(
    (
        'purchase_price',
        'grading_fee',
        'sale_total',
        'shipping',
        'sale_fee',
        'jpy_exchange_rate',
        'expected_net',
    ),
    [
        pytest.param(10, 100, None, None, None, None, None, id='no_sale'),
        pytest.param(10, 100, 9.64, 3.21, 2.87, 140.55, 390, id='net_positive'),
        pytest.param(1000, 100, 9.64, 3.21, 2.87, 140.55, -600, id='positive_ret_net_neg'),
        pytest.param(10, 1000, 5.49, 3.27, 2.99, 140.55, -1118, id='negative_ret_net_neg'),
    ],
)
def test_net_jpy(
    db_session: Session,
    item_with_submissions_factory: Callable[..., Item],
    purchase_price: int,
    grading_fee: int,
    sale_total: float | None,
    shipping: float | None,
    sale_fee: float | None,
    jpy_exchange_rate: float | None,
    expected_net: int | None,
) -> None:
    item = item_with_submissions_factory(
        grading_record_ids=[1],
        submission_numbers=[1],
        grading_fees=[grading_fee],
        grades=[1],
        certs=[1],
        is_cracked_flags=[False],
        purchase_price=purchase_price,
        sale_total=sale_total,
        shipping=shipping,
        sale_fee=sale_fee,
        jpy_exchange_rate=jpy_exchange_rate,
    )
    # Python side
    assert item.net_jpy == expected_net
    # DB side
    db_item = crud.get_item(db=db_session, item_id=item.id)
    assert db_item is not None
    assert db_item.net_jpy == expected_net


@pytest.mark.parametrize(
    (
        'purchase_price',
        'grading_fee',
        'sale_total',
        'shipping',
        'sale_fee',
        'jpy_exchange_rate',
        'expected_percent',
    ),
    [
        pytest.param(10, 100, None, None, None, None, None, id='no_sale'),
        pytest.param(0, None, 9.55, 3.33, 2.11, 140.55, 0.0, id='no_costs'),
        pytest.param(10, 100, 9.64, 3.21, 2.87, 140.55, 354.55, id='net_positive'),
        pytest.param(1000, 100, 9.64, 3.21, 2.87, 140.55, -54.55, id='positive_ret_net_neg'),
        pytest.param(10, 100, 5.49, 3.27, 2.99, 140.55, -198.18, id='negative_ret_net_neg'),
    ],
)
def test_net_percent(
    db_session: Session,
    item_with_submissions_factory: Callable[..., Item],
    purchase_price: int,
    grading_fee: int | None,
    sale_total: float | None,
    shipping: float | None,
    sale_fee: float | None,
    jpy_exchange_rate: float | None,
    expected_percent: float | None,
) -> None:
    item = item_with_submissions_factory(
        grading_record_ids=[1],
        submission_numbers=[1],
        grading_fees=[grading_fee],
        grades=[1],
        certs=[1],
        is_cracked_flags=[False],
        purchase_price=purchase_price,
        sale_total=sale_total,
        shipping=shipping,
        sale_fee=sale_fee,
        jpy_exchange_rate=jpy_exchange_rate,
    )
    # Python side
    assert item.net_percent == expected_percent
    # DB side
    db_item = crud.get_item(db=db_session, item_id=item.id)
    assert db_item is not None
    assert db_item.net_percent == expected_percent
    # SQL expression side
    sql_percent = db_session.execute(
        select(Item.net_percent).where(Item.id == item.id),
    ).scalar()
    assert sql_percent == expected_percent


@pytest.mark.parametrize(
    ('grading_fee', 'expected_profit'),
    [
        pytest.param(50, 650, id='with_fee'),
        pytest.param(None, 700, id='fee_not_recorded'),
    ],
)
def test_submission_profit_on_sold(
    item_with_submissions_factory: Callable[..., Item],
    grading_fee: int | None,
    expected_profit: int,
) -> None:
    item = item_with_submissions_factory(
        grading_fees=[grading_fee],
        purchase_price=1000,
        import_fee=100,
        sale_total=20.0,
        shipping=1.0,
        sale_fee=1.0,
        jpy_exchange_rate=100.0,
    )
    submission = item.submissions[0].submission
    assert submission.profit_on_sold == expected_profit
    assert submission.profit_per_sold == expected_profit
    assert submission.profit_per_closed == expected_profit


@pytest.mark.parametrize(
    ('is_cracked', 'expected_card_cost', 'expected_return_jpy'),
    [
        pytest.param(False, 1100, 1800, id='not_cracked'),
        pytest.param(True, 0, None, id='cracked'),
    ],
)
def test_grading_record_card_cost_and_return_jpy(
    item_with_submissions_factory: Callable[..., Item],
    is_cracked: bool,
    expected_card_cost: int,
    expected_return_jpy: int | None,
) -> None:
    item = item_with_submissions_factory(
        is_cracked_flags=[is_cracked],
        purchase_price=1000,
        import_fee=100,
        sale_total=20.0,
        shipping=1.0,
        sale_fee=1.0,
        jpy_exchange_rate=100.0,
    )
    record = item.submissions[0]
    assert record.card_cost == expected_card_cost
    assert record.return_jpy == expected_return_jpy


@pytest.mark.parametrize(
    'field',
    [
        pytest.param('card_cost', id='card_cost'),
        pytest.param('total_cost', id='total_cost'),
        pytest.param('return_jpy', id='return_jpy'),
        pytest.param('net_jpy', id='net_jpy'),
    ],
)
@pytest.mark.usefixtures('records_for_search')
def test_grading_record_sql_expression_matches_python(db_session: Session, field: str) -> None:
    records = db_session.execute(select(GradingRecord)).scalars().all()
    sql_values = db_session.execute(select(GradingRecord.id, getattr(GradingRecord, field))).all()

    assert len(records) == 3
    assert {r.id: getattr(r, field) for r in records} == {row[0]: row[1] for row in sql_values}


@pytest.mark.parametrize(
    ('is_cracked', 'expected_total_cost', 'expected_net_jpy'),
    [
        pytest.param(False, 3100, 1700, id='not_cracked'),
        pytest.param(True, 2000, None, id='cracked'),
    ],
)
def test_grading_record_total_cost_and_net_jpy(
    item_with_submissions_factory: Callable[..., Item],
    is_cracked: bool,
    expected_total_cost: int,
    expected_net_jpy: int | None,
) -> None:
    item = item_with_submissions_factory(
        is_cracked_flags=[is_cracked],
        grading_fees=[2000],
        purchase_price=1000,
        import_fee=100,
        sale_total=50.0,
        shipping=1.0,
        sale_fee=1.0,
        jpy_exchange_rate=100.0,
    )
    record = item.submissions[0]
    assert record.total_cost == expected_total_cost
    assert record.net_jpy == expected_net_jpy


def test_submission_totals_cracked_then_resubmitted_and_sold(
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory(
        grading_record_ids=[1, 2],
        submission_ids=[1, 2],
        submission_numbers=[1, 2],
        grading_fees=[1000, 2000],
        is_cracked_flags=[True, False],
        purchase_price=1000,
        import_fee=100,
        sale_total=50.0,
        shipping=1.0,
        sale_fee=1.0,
        jpy_exchange_rate=100.0,
    )
    cracked_sub, resub = (r.submission for r in sorted(item.submissions, key=lambda r: r.id))

    assert cracked_sub.card_cost == 0
    assert cracked_sub.total_cost == 1000
    assert cracked_sub.total_return == 0
    assert cracked_sub.total_profit == -1000
    assert cracked_sub.profit_on_sold == 0
    assert cracked_sub.num_sold == 0
    assert cracked_sub.num_closed == 1

    assert resub.card_cost == 1100
    assert resub.total_cost == 3100
    assert resub.total_return == 4800
    assert resub.total_profit == 1700
    assert resub.profit_on_sold == 1700
    assert resub.num_sold == 1
    assert resub.num_closed == 1


def test_grading_record_is_newest_for_item(
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory(
        grading_record_ids=[1, 2],
        submission_ids=[1, 2],
        submission_numbers=[2, 1],
        grading_fees=[1000, 1000],
        grades=[9.0, 8.0],
        certs=[11111, 22222],
    )
    newest_flags = {
        record.submission_number: record.is_newest_for_item for record in item.submissions
    }
    assert newest_flags == {1: False, 2: True}


@pytest.mark.parametrize(
    ('selling_platform', 'expected_currency'),
    [
        pytest.param(None, None, id='no_platform'),
        pytest.param(item_enums.SellingPlatform.EBAY, item_enums.SaleCurrency.USD, id='ebay'),
        pytest.param(
            item_enums.SellingPlatform.MERCARI, item_enums.SaleCurrency.JPY, id='mercari'
        ),
    ],
)
def test_item_sale_currency(
    item_factory: ItemFactory,
    selling_platform: item_enums.SellingPlatform | None,
    expected_currency: item_enums.SaleCurrency | None,
) -> None:
    item = item_factory.get(selling_platform=selling_platform)
    assert item.sale_currency == expected_currency


@pytest.mark.parametrize(
    ('is_cracked_flags', 'num_submissions', 'cracked'),
    [
        pytest.param([], 0, False, id='no_submissions'),
        pytest.param([False], 1, False, id='not_cracked'),
        pytest.param([True, False], 2, True, id='older_record_cracked'),
    ],
)
def test_item_submission_history_matches_sql(
    db_session: Session,
    item_factory: ItemFactory,
    item_with_submissions_factory: Callable[..., Item],
    is_cracked_flags: list[bool],
    num_submissions: int,
    *,
    cracked: bool,
) -> None:
    if is_cracked_flags:
        ids = list(range(1, len(is_cracked_flags) + 1))
        item = item_with_submissions_factory(
            idx=1,
            grading_record_ids=ids,
            submission_ids=ids,
            submission_numbers=ids,
            intent=Intent.GRADE,
            is_cracked_flags=is_cracked_flags,
        )
    else:
        item = item_factory.get(idx=1)
    db_session.add(item)
    db_session.flush()

    in_sql = db_session.execute(
        select(Item.num_submissions, Item.cracked_from_submission),
    ).one()

    assert (item.num_submissions, item.cracked_from_submission) == (num_submissions, cracked)
    assert tuple(in_sql) == (num_submissions, cracked)
