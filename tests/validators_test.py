from collections.abc import Callable
from datetime import date

import pytest
from pydantic import BaseModel

from src import (
    item_enums,
    validators,
)
from src.errors import InvalidFieldsError
from src.models import Item
from src.schemas import (
    ExpenseCreate,
    ExpenseUpdate,
    GradingRecordUpdate,
    ItemCreate,
    ItemUpdate,
    RefundCreate,
    RefundUpdate,
    RemunerationCreate,
    RemunerationUpdate,
)

from .conftest import (
    GradingRecordFactory,
    ItemCreateFactory,
    ItemFactory,
    SubmissionFactory,
    purchase_grading,
)


def test_check_valid_grading_record_update_already_graded(
    grading_record_factory: GradingRecordFactory,
) -> None:
    record = grading_record_factory.get(grading_fee=1000, grade=9.0, cert=10000)
    update = GradingRecordUpdate()
    validators.check_valid_grading_record_update(record, update)


def test_check_valid_grading_record_update_changes_ok(
    grading_record_factory: GradingRecordFactory,
) -> None:
    record = grading_record_factory.get(grading_fee=None, grade=None, cert=None)
    update = GradingRecordUpdate(grading_fee=100, grade=9.5, cert=12345)
    validators.check_valid_grading_record_update(record, update)


def test_check_valid_grading_record_update_changes_ng(
    grading_record_factory: GradingRecordFactory,
) -> None:
    record = grading_record_factory.get(grading_fee=None, grade=None, cert=None)
    update = GradingRecordUpdate(grading_fee=100, grade=9.5, cert=None)
    with pytest.raises(
        ValueError,
        match=(
            'A grading record requires grading fee, grade, and cert to all be set, or all be none'
        ),
    ):
        validators.check_valid_grading_record_update(record, update)


def test_check_valid_grading_record_update_full_removal_ok(
    grading_record_factory: GradingRecordFactory,
) -> None:
    record = grading_record_factory.get(grading_fee=1000, grade=9.0, cert=10000)
    update = GradingRecordUpdate.model_validate({'grading_fee': '', 'grade': '', 'cert': ''})
    validators.check_valid_grading_record_update(record, update)


@pytest.mark.parametrize(
    'form_data',
    [
        pytest.param(
            {'grading_fee': '1000', 'grade': '9.0', 'cert': ''},
            id='removes_cert',
        ),
        pytest.param(
            {'grading_fee': '1000', 'grade': '', 'cert': '10000'},
            id='removes_grade',
        ),
        pytest.param(
            {'grading_fee': '', 'grade': '9.0', 'cert': '10000'},
            id='removes_grading_fee',
        ),
        pytest.param(
            {'cert': ''},
            id='removes_cert_only_field_sent',
        ),
    ],
)
def test_check_valid_grading_record_update_partial_removal_ng(
    grading_record_factory: GradingRecordFactory,
    form_data: dict[str, str],
) -> None:
    record = grading_record_factory.get(grading_fee=1000, grade=9.0, cert=10000)
    update = GradingRecordUpdate.model_validate(form_data)
    with pytest.raises(
        ValueError,
        match=(
            'A grading record requires grading fee, grade, and cert to all be set, or all be none'
        ),
    ):
        validators.check_valid_grading_record_update(record, update)


def test_check_item_can_return_to_submitted_ok(item_factory: ItemFactory) -> None:
    item = item_factory.get(
        status=item_enums.Status.STORAGE,
        intent=item_enums.Intent.KEEP,
    )
    validators.check_item_can_return_to_submitted(item)


@pytest.mark.parametrize(
    ('intent', 'grades', 'is_cracked_flags'),
    [
        pytest.param(item_enums.Intent.GRADE, [None], [False], id='grade_awaiting_return'),
        pytest.param(item_enums.Intent.GRADE, [9.0], [True], id='grade_latest_cracked'),
        pytest.param(item_enums.Intent.KEEP, [9.0], [False], id='keep_graded'),
        pytest.param(None, [9.0], [False], id='no_intent_update_graded'),
    ],
)
def test_check_grade_intent_allowed_ok(
    item_with_submissions_factory: Callable[..., Item],
    intent: item_enums.Intent | None,
    grades: list[float | None],
    is_cracked_flags: list[bool],
) -> None:
    item = item_with_submissions_factory(
        grading_fees=[1000] if grades[0] is not None else None,
        grades=grades,
        certs=[12345] if grades[0] is not None else None,
        is_cracked_flags=is_cracked_flags,
    )
    validators.check_grade_intent_allowed(item, intent)


@pytest.mark.parametrize(
    ('record_idx', 'is_cracked'),
    [
        pytest.param(0, True, id='older_stays_cracked'),
        pytest.param(1, False, id='latest_uncracked'),
        pytest.param(1, True, id='latest_cracked'),
    ],
)
def test_check_older_record_stays_cracked_ok(
    item_with_submissions_factory: Callable[..., Item],
    record_idx: int,
    is_cracked: bool,
) -> None:
    item = item_with_submissions_factory(
        grading_record_ids=[1, 2],
        submission_ids=[1, 2],
        submission_numbers=[1, 2],
        is_cracked_flags=[True, False],
    )
    records = sorted(item.submissions, key=lambda s: s.submission_number)
    update = GradingRecordUpdate(is_cracked=is_cracked)
    validators.check_older_record_stays_cracked(records[record_idx], update, item)


def test_check_older_record_stays_cracked_single_record_ok(
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory(is_cracked_flags=[True])
    update = GradingRecordUpdate(is_cracked=False)
    validators.check_older_record_stays_cracked(item.submissions[0], update, item)


def test_check_older_record_stays_cracked_ng(
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory(
        grading_record_ids=[1, 2],
        submission_ids=[1, 2],
        submission_numbers=[1, 2],
        is_cracked_flags=[True, False],
    )
    older_record = min(item.submissions, key=lambda s: s.submission_number)
    update = GradingRecordUpdate(is_cracked=False)
    with pytest.raises(ValueError, match='must stay marked as cracked'):
        validators.check_older_record_stays_cracked(older_record, update, item)


@pytest.mark.parametrize(
    'is_cracked_flags',
    [
        pytest.param([True], id='single_cracked'),
        pytest.param([True, True], id='multiple_cracked'),
    ],
)
def test_check_all_grading_records_are_cracked_ok(
    item_with_submissions_factory: Callable[..., Item],
    is_cracked_flags: list[bool],
) -> None:
    n = len(is_cracked_flags)
    item = item_with_submissions_factory(
        grading_record_ids=list(range(1, n + 1)),
        submission_ids=list(range(1, n + 1)),
        submission_numbers=list(range(1, n + 1)),
        is_cracked_flags=is_cracked_flags,
    )
    validators.check_all_grading_records_are_cracked(item)


def test_check_all_grading_records_are_cracked_no_records_ok(item_factory: ItemFactory) -> None:
    validators.check_all_grading_records_are_cracked(item_factory.get())


def test_check_all_grading_records_are_cracked_ng(
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory(
        grading_record_ids=[1, 2],
        submission_ids=[1, 2],
        submission_numbers=[1, 2],
        is_cracked_flags=[True, False],
    )
    with pytest.raises(ValueError, match='has a grading record that is not marked as cracked'):
        validators.check_all_grading_records_are_cracked(item)


def test_check_grade_intent_allowed_no_submissions(item_factory: ItemFactory) -> None:
    validators.check_grade_intent_allowed(item_factory.get(), item_enums.Intent.GRADE)


def test_check_grade_intent_allowed_graded_ng(
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory(grading_fees=[1000], grades=[9.0], certs=[12345])
    with pytest.raises(ValueError, match='cannot have an intent of GRADE'):
        validators.check_grade_intent_allowed(item, item_enums.Intent.GRADE)


def test_check_grade_intent_allowed_uses_latest_record(
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory(
        grading_record_ids=[1, 2],
        submission_ids=[1, 2],
        submission_numbers=[1, 2],
        grading_fees=[1000, 1000],
        grades=[9.0, 10.0],
        certs=[111, 222],
        is_cracked_flags=[True, False],
    )
    with pytest.raises(ValueError, match='cannot have an intent of GRADE'):
        validators.check_grade_intent_allowed(item, item_enums.Intent.GRADE)


def test_check_item_can_return_to_submitted_ng_populated_fields(
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(
        status=item_enums.Status.LISTED,
        intent=item_enums.Intent.GRADE,
        list_price=2000.0,
        list_type=item_enums.ListingType.AUCTION,
        list_date=date(2026, 1, 1),
    )
    with pytest.raises(ValueError, match='must have the following fields cleared first'):
        validators.check_item_can_return_to_submitted(item)


def test_check_item_valid_after_update_ok(item_factory: ItemFactory) -> None:
    item = item_factory.get(
        status=item_enums.Status.LISTED,
        selling_platform=item_enums.SellingPlatform.EBAY,
        intent=item_enums.Intent.SELL,
        list_price=10.0,
        list_type=item_enums.ListingType.FIXED,
        list_date=date(2025, 6, 1),
    )
    update = ItemUpdate(
        status=item_enums.Status.CLOSED,
        sale_total=20.0,
        sale_date=date(2025, 6, 2),
        shipping=1.0,
        sale_fee=1.0,
        jpy_exchange_rate=140.0,
    )
    validators.check_item_valid_after_update(item, update)


def test_check_item_valid_after_update_removing_selling_platform_from_closed_item(
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(
        status=item_enums.Status.CLOSED,
        selling_platform=item_enums.SellingPlatform.EBAY,
        intent=item_enums.Intent.SELL,
        list_price=10.0,
        list_type=item_enums.ListingType.FIXED,
        list_date=date(2025, 6, 1),
        sale_total=20.0,
        sale_date=date(2025, 6, 2),
        shipping=1.0,
        sale_fee=1.0,
        jpy_exchange_rate=140.0,
    )
    update = ItemUpdate(selling_platform=None)
    with pytest.raises(
        ValueError, match=r"requires the following missing fields: \['selling_platform'\]"
    ):
        validators.check_item_valid_after_update(item, update)


def test_check_item_valid_after_update_stale_listing_fields(item_factory: ItemFactory) -> None:
    item = item_factory.get(
        status=item_enums.Status.LISTED,
        intent=item_enums.Intent.SELL,
        list_price=10.0,
        list_type=item_enums.ListingType.FIXED,
        list_date=date(2025, 6, 1),
    )
    update = ItemUpdate(
        status=item_enums.Status.STORAGE,
        list_type=item_enums.ListingType.NO_LIST,
    )
    with pytest.raises(ValueError, match='requires the following fields to be null'):
        validators.check_item_valid_after_update(item, update)


def test_check_item_valid_after_update_date_conflict(item_factory: ItemFactory) -> None:
    item = item_factory.get(
        status=item_enums.Status.CLOSED,
        selling_platform=item_enums.SellingPlatform.EBAY,
        intent=item_enums.Intent.SELL,
        list_price=10.0,
        list_type=item_enums.ListingType.FIXED,
        list_date=date(2025, 6, 1),
        sale_total=20.0,
        sale_date=date(2025, 6, 2),
        shipping=1.0,
        sale_fee=1.0,
        jpy_exchange_rate=140.0,
    )
    update = ItemUpdate(sale_date=date(2025, 5, 20))
    with pytest.raises(ValueError, match='Sale date cannot be before listing date'):
        validators.check_item_valid_after_update(item, update)


def test_check_item_valid_after_update_names_fields_of_failed_model_validator(
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(
        status=item_enums.Status.CLOSED,
        selling_platform=item_enums.SellingPlatform.EBAY,
        intent=item_enums.Intent.SELL,
        list_price=10.0,
        list_type=item_enums.ListingType.FIXED,
        list_date=date(2025, 6, 1),
        sale_total=20.0,
        sale_date=date(2025, 6, 2),
        shipping=1.0,
        sale_fee=1.0,
        jpy_exchange_rate=140.0,
    )
    update = ItemUpdate(sale_date=date(2025, 5, 20))
    with pytest.raises(InvalidFieldsError) as exc_info:
        validators.check_item_valid_after_update(item, update)
    assert exc_info.value.fields == ('sale_date', 'list_date')


def test_check_valid_intent_or_status_update_names_status_and_intent() -> None:
    with pytest.raises(InvalidFieldsError) as exc_info:
        validators.check_valid_intent_or_status_update(
            item_enums.Intent.SELL,
            item_enums.Status.CLOSED,
            None,
            item_enums.Status.SUBMITTED,
        )
    assert exc_info.value.fields == ('status', 'intent')


def test_check_no_duplicate_items_in_submission_no_duplicate() -> None:
    item_ids = [1, 2, 3]
    validators.check_no_duplicate_items_in_submission(item_ids)


def test_check_no_duplicate_items_in_submission_has_duplicate() -> None:
    item_ids = [1, 2, 1]
    with pytest.raises(
        ValueError,
        match='Cannot add the same item to a submission more than once',
    ):
        validators.check_no_duplicate_items_in_submission(item_ids)


@pytest.mark.parametrize(
    ('update', 'create_schema'),
    [
        pytest.param(ItemUpdate(), ItemCreate, id='item'),
        pytest.param(RefundUpdate(), RefundCreate, id='refund'),
        pytest.param(RemunerationUpdate(), RemunerationCreate, id='remuneration'),
        pytest.param(ExpenseUpdate(), ExpenseCreate, id='expense'),
    ],
)
def test_check_required_fields_not_removed_no_changes(
    update: validators.SupportsModelKwargs,
    create_schema: type[BaseModel],
) -> None:
    validators.check_required_fields_not_removed(update, create_schema)


@pytest.mark.parametrize(
    ('update', 'create_schema'),
    [
        pytest.param(
            ItemUpdate.model_validate({'name': 'Golem', 'purchase_grade': ''}),
            ItemCreate,
            id='item_purchase_grade',
        ),
        pytest.param(RefundUpdate(item_id=None), RefundCreate, id='refund_item_id'),
        pytest.param(
            RemunerationUpdate(item_id=None),
            RemunerationCreate,
            id='remuneration_item_id',
        ),
    ],
)
def test_check_required_fields_not_removed_clearing_nullable_field(
    update: validators.SupportsModelKwargs,
    create_schema: type[BaseModel],
) -> None:
    validators.check_required_fields_not_removed(update, create_schema)


@pytest.mark.parametrize(
    ('update', 'create_schema'),
    [
        pytest.param(
            ItemUpdate.model_validate({'name': ''}),
            ItemCreate,
            id='item_name',
        ),
        pytest.param(
            ItemUpdate.model_validate({'name': '', 'purchase_price': ''}),
            ItemCreate,
            id='item_multiple_fields',
        ),
        pytest.param(
            RefundUpdate(refund_amount_usd=None),
            RefundCreate,
            id='refund_amount_usd',
        ),
        pytest.param(RefundUpdate(refund_date=None), RefundCreate, id='refund_date'),
        pytest.param(RefundUpdate(refund_reason=None), RefundCreate, id='refund_reason'),
        pytest.param(
            RefundUpdate(usd_to_jpy_rate=None),
            RefundCreate,
            id='refund_usd_to_jpy_rate',
        ),
        pytest.param(
            RemunerationUpdate(remuneration_amount_jpy=None),
            RemunerationCreate,
            id='remuneration_amount_jpy',
        ),
        pytest.param(
            RemunerationUpdate(remuneration_date=None),
            RemunerationCreate,
            id='remuneration_date',
        ),
        pytest.param(
            RemunerationUpdate(remuneration_source=None),
            RemunerationCreate,
            id='remuneration_source',
        ),
        pytest.param(ExpenseUpdate(order_item=None), ExpenseCreate, id='expense_order_item'),
        pytest.param(ExpenseUpdate(order_type=None), ExpenseCreate, id='expense_order_type'),
        pytest.param(ExpenseUpdate(volume=None), ExpenseCreate, id='expense_volume'),
        pytest.param(ExpenseUpdate(cost_jpy=None), ExpenseCreate, id='expense_cost_jpy'),
        pytest.param(ExpenseUpdate(expense_date=None), ExpenseCreate, id='expense_date'),
        pytest.param(
            ExpenseUpdate(expense_location=None),
            ExpenseCreate,
            id='expense_location',
        ),
    ],
)
def test_check_required_fields_not_removed_raises_on_required_field_removal(
    update: validators.SupportsModelKwargs,
    create_schema: type[BaseModel],
) -> None:
    with pytest.raises(ValueError, match='The following fields cannot be removed'):
        validators.check_required_fields_not_removed(update, create_schema)


def test_check_status_change_to_submitted_valid_pending(
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory()
    validators.check_status_change_to_submitted_valid(item)


def test_check_status_change_to_submitted_valid_no_records(
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get()
    with pytest.raises(ValueError, match='can only be set to SUBMITTED by adding it'):
        validators.check_status_change_to_submitted_valid(item)


def test_check_status_change_to_submitted_valid_already_graded(
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory(grading_fees=[1000], grades=[9.0], certs=[12345])
    with pytest.raises(
        ValueError,
        match='An item can only be set to SUBMITTED by adding it to a submission',
    ):
        validators.check_status_change_to_submitted_valid(item)


def test_check_status_change_to_submitted_valid_cracked_item(
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory(is_cracked_flags=[True])
    with pytest.raises(
        ValueError,
        match='An item can only be set to SUBMITTED by adding it to a submission',
    ):
        validators.check_status_change_to_submitted_valid(item)


def test_check_new_item_not_submitted_is_not_submitted(
    item_create_factory: ItemCreateFactory,
) -> None:
    validators.check_new_item_not_submitted(item_create_factory.get())


def test_check_new_item_not_submitted_is_submitted(
    item_create_factory: ItemCreateFactory,
) -> None:
    item = item_create_factory.get(
        status=item_enums.Status.SUBMITTED,
        intent=item_enums.Intent.GRADE,
    )
    with pytest.raises(ValueError, match='cannot be created with a status of SUBMITTED'):
        validators.check_new_item_not_submitted(item)


def test_check_valid_submission_field_update_clearing_required_field(
    submission_factory: SubmissionFactory,
) -> None:
    submission = submission_factory.get()
    with pytest.raises(ValueError, match='Submission number cannot be empty'):
        validators.check_valid_submission_field_update(submission, 'submission_number', None)


def test_check_valid_submission_field_update_clearing_nullable_field(
    submission_factory: SubmissionFactory,
) -> None:
    submission = submission_factory.get(return_date=date(2025, 6, 1))
    validators.check_valid_submission_field_update(submission, 'return_date', None)


def test_check_valid_submission_field_update_invalid_date_order(
    submission_factory: SubmissionFactory,
) -> None:
    submission = submission_factory.get(submission_date=date(2025, 6, 1))
    with pytest.raises(ValueError, match='Return date cannot be before submission date'):
        validators.check_valid_submission_field_update(
            submission,
            'return_date',
            date(2025, 5, 1),
        )


@pytest.mark.parametrize(
    ('intent', 'purchase_grade'),
    [
        pytest.param(item_enums.Intent.RESUB, 9.0, id='resub_with_grade'),
        pytest.param(item_enums.Intent.SELL, None, id='not_resub_without_grade'),
    ],
)
def test_check_new_item_resub_has_grade_ok(
    item_create_factory: ItemCreateFactory,
    intent: item_enums.Intent,
    purchase_grade: float | None,
) -> None:
    item = item_create_factory.get(intent=intent, **purchase_grading(purchase_grade))
    validators.check_new_item_resub_has_grade(item)


@pytest.mark.parametrize(
    ('purchase_grade', 'cracked_from_purchase'),
    [
        pytest.param(None, False, id='no_grade'),
        pytest.param(9.0, True, id='cracked_from_purchase'),
    ],
)
def test_check_new_item_resub_has_grade_ng(
    item_create_factory: ItemCreateFactory,
    purchase_grade: float | None,
    cracked_from_purchase: bool,
) -> None:
    item = item_create_factory.get(
        intent=item_enums.Intent.RESUB,
        **purchase_grading(purchase_grade),
        cracked_from_purchase=cracked_from_purchase,
    )
    with pytest.raises(ValueError, match='can only have an intent of RESUB if it has a grade'):
        validators.check_new_item_resub_has_grade(item)


@pytest.mark.parametrize(
    ('purchase_grade', 'update'),
    [
        pytest.param(9.0, ItemUpdate(intent=item_enums.Intent.RESUB), id='has_purchase_grade'),
        pytest.param(
            None,
            ItemUpdate(intent=item_enums.Intent.RESUB, **purchase_grading(9.0)),
            id='update_sets_purchase_grade',
        ),
        pytest.param(None, ItemUpdate(intent=item_enums.Intent.SELL), id='not_resub'),
    ],
)
def test_check_resub_intent_has_grade_no_submissions_ok(
    item_factory: ItemFactory,
    purchase_grade: float | None,
    update: ItemUpdate,
) -> None:
    item = item_factory.get(**purchase_grading(purchase_grade))
    validators.check_resub_intent_has_grade(item, update)


@pytest.mark.parametrize(
    ('purchase_grade', 'update'),
    [
        pytest.param(None, ItemUpdate(intent=item_enums.Intent.RESUB), id='no_purchase_grade'),
        pytest.param(
            9.0,
            ItemUpdate(intent=item_enums.Intent.RESUB, cracked_from_purchase=True),
            id='update_sets_cracked_from_purchase',
        ),
    ],
)
def test_check_resub_intent_has_grade_no_submissions_ng(
    item_factory: ItemFactory,
    purchase_grade: float | None,
    update: ItemUpdate,
) -> None:
    item = item_factory.get(**purchase_grading(purchase_grade))
    with pytest.raises(ValueError, match='to RESUB because it does not have a grade'):
        validators.check_resub_intent_has_grade(item, update)


def test_check_resub_intent_has_grade_graded_record_ok(
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.GRADE,
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
    )
    validators.check_resub_intent_has_grade(item, ItemUpdate(intent=item_enums.Intent.RESUB))


@pytest.mark.parametrize(
    ('grade', 'is_cracked'),
    [
        pytest.param(None, False, id='open_record'),
        pytest.param(9.0, True, id='cracked_record'),
    ],
)
def test_check_resub_intent_has_grade_latest_record_ng(
    item_with_submissions_factory: Callable[..., Item],
    grade: float | None,
    is_cracked: bool,
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.GRADE,
        **purchase_grading(9.5),
        grades=[grade],
        is_cracked_flags=[is_cracked],
    )
    with pytest.raises(ValueError, match='to RESUB because it does not have a grade'):
        validators.check_resub_intent_has_grade(item, ItemUpdate(intent=item_enums.Intent.RESUB))


def test_check_resub_intent_has_grade_already_resub_ok(
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.RESUB,
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
        is_cracked_flags=[True],
    )
    validators.check_resub_intent_has_grade(item, ItemUpdate(intent=item_enums.Intent.RESUB))


def test_check_resub_grade_removal_confirmed_ok(item_factory: ItemFactory) -> None:
    item = item_factory.get(intent=item_enums.Intent.RESUB, **purchase_grading(9.0))
    validators.check_resub_grade_removal_confirmed(item, confirmed=True)


def test_check_resub_grade_removal_confirmed_ng(item_factory: ItemFactory) -> None:
    item = item_factory.get(intent=item_enums.Intent.RESUB, **purchase_grading(9.0))
    with pytest.raises(ValueError, match='has an intent of RESUB, so removing its grade must be'):
        validators.check_resub_grade_removal_confirmed(item, confirmed=False)


def test_check_required_fields_not_removed_names_removed_fields() -> None:
    update = ItemUpdate.model_validate({'name': '', 'set_name': '', 'details': ''})
    with pytest.raises(InvalidFieldsError) as exc_info:
        validators.check_required_fields_not_removed(update, ItemCreate)
    assert exc_info.value.fields == ('name', 'set_name')
