from collections.abc import Sequence
from datetime import date

from sqlalchemy import (
    and_,
    case,
    desc,
    extract,
    func,
    literal,
    select,
    tuple_,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from .analytics import SalesTotals
from .database import Base
from .item_enums import (
    GradingCompany,
    Intent,
    SaleCurrency,
    SellingPlatform,
    Status,
)
from .models import (
    Expense,
    GradingRecord,
    Item,
    Refund,
    Remuneration,
    Submission,
)
from .schemas import (
    ExpenseCreate,
    ExpenseUpdate,
    GradingRecordCreate,
    GradingRecordSearch,
    GradingRecordUpdate,
    ItemCreate,
    ItemSearch,
    ItemUpdate,
    RefundCreate,
    RefundUpdate,
    RemunerationCreate,
    RemunerationUpdate,
    SubmissionCreate,
)
from .search_filters import (
    GRADING_RECORD_SEARCH_MODELS,
    build_search_filters,
)
from .state_rules import (
    get_item_intent_change_after_record_edit,
    get_item_status_change_after_record_delete,
    get_item_status_change_after_record_edit,
)
from .totals import ItemTotals
from .validators import (
    SupportsModelKwargs,
    check_all_grading_records_are_cracked,
    check_grade_intent_allowed,
    check_intent,
    check_item_can_return_to_submitted,
    check_item_valid_after_update,
    check_new_item_not_submitted,
    check_new_item_resub_has_grade,
    check_no_duplicate_items_in_submission,
    check_older_record_stays_cracked,
    check_required_fields_not_removed,
    check_resub_grade_removal_confirmed,
    check_resub_intent_has_grade,
    check_status,
    check_status_change_to_submitted_valid,
    check_valid_grading_record_update,
    check_valid_intent_or_status_update,
    check_valid_submission_field_update,
)


def create_item(
    db: Session,
    item: ItemCreate,
) -> Item:
    check_new_item_not_submitted(item)
    check_new_item_resub_has_grade(item)
    item_data = item.to_model_kwargs(
        exclude={
            'total_cost',
            'total_fees',
            'sale_return',
            'return_jpy',
            'net_jpy',
            'net_percent',
        },
    )
    db_item = Item(**item_data)
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    return db_item


def get_item(
    db: Session,
    item_id: int,
) -> Item | None:
    return db.query(Item).filter(Item.id == item_id).first()


def get_item_totals(db: Session, search_params: ItemSearch | None = None) -> ItemTotals:
    usd_platforms = [p for p in SellingPlatform if p.sale_currency == SaleCurrency.USD]
    sold_in_usd = Item.selling_platform.in_(usd_platforms)
    statement = select(
        func.coalesce(func.sum(Item.purchase_price_for_totals), 0),
        func.coalesce(func.sum(Item.total_grading_fees), 0),
        func.coalesce(func.sum(Item.total_cost_for_totals), 0),
        func.coalesce(func.sum(Item.return_jpy), 0),
        func.coalesce(func.sum(Item.net_jpy), 0),
        func.coalesce(func.sum(case((Item.net_jpy.is_not(None), Item.total_cost))), 0),
        func.coalesce(func.sum(case((sold_in_usd, Item.sale_total))), 0),
    )
    filters = item_search_filters(search_params)
    if filters:
        statement = statement.where(and_(*filters))
    row = db.execute(statement).one()
    return ItemTotals(
        purchase_price=int(row[0]),
        grading_fees=int(row[1]),
        total_cost=int(row[2]),
        return_jpy=int(row[3]),
        net_jpy=int(row[4]),
        sold_cost=int(row[5]),
        sale_total_usd=round(row[6], 2),
    )


def get_monthly_purchases(db: Session) -> dict[date, int]:
    """Purchase price + import fee of the items bought in each month, keyed by its first day"""
    year = extract('year', Item.purchase_date)
    month = extract('month', Item.purchase_date)
    statement = select(
        year,
        month,
        func.sum(Item.purchase_price_for_totals + Item.import_fee),
    ).group_by(year, month)
    return {date(y, m, 1): int(total) for y, m, total in db.execute(statement)}


def get_monthly_sales(db: Session) -> dict[date, SalesTotals]:
    """Return and net profit of the items sold in each month, keyed by its first day"""
    year = extract('year', Item.sale_date)
    month = extract('month', Item.sale_date)
    statement = (
        select(year, month, func.sum(Item.return_jpy), func.sum(Item.net_jpy))
        .where(Item.sale_date.is_not(None), Item.return_jpy.is_not(None))
        .group_by(year, month)
    )
    return {
        date(y, m, 1): SalesTotals(return_jpy=int(return_jpy), net_jpy=int(net_jpy))
        for y, m, return_jpy, net_jpy in db.execute(statement)
    }


def get_monthly_grading_fees(db: Session) -> dict[date, int]:
    """
    Grading fees of the submissions returned in each month, keyed by its first day. Submissions
    without a return date are left out.
    """
    year = extract('year', Submission.return_date)
    month = extract('month', Submission.return_date)
    statement = (
        select(year, month, func.sum(GradingRecord.grading_fee))
        .join(GradingRecord.submission)
        .where(Submission.return_date.is_not(None), GradingRecord.grading_fee.is_not(None))
        .group_by(year, month)
    )
    return {date(y, m, 1): int(total) for y, m, total in db.execute(statement)}


def delete_item_by_id(
    db: Session,
    item_id: int,
) -> bool:
    item = get_item(db, item_id)
    if item is None:
        return False
    db.delete(item)
    db.commit()
    return True


def item_search_filters(search_params: ItemSearch | None) -> list[ColumnElement[bool]]:
    if search_params is None:
        return []
    return build_search_filters(search_params.model_dump(exclude_unset=True))


def search_for_items(
    db: Session,
    search_params: ItemSearch,
    *,
    before_id: int | None = None,
    limit: int | None = None,
) -> Sequence[Item]:
    filters = item_search_filters(search_params)
    if before_id is not None:
        filters.append(Item.id < before_id)
    statement = select(Item).order_by(Item.id.desc()).limit(limit)
    if filters:
        statement = statement.where(and_(*filters))
    return db.execute(statement).scalars().all()


def count_items(db: Session, search_params: ItemSearch | None = None) -> int:
    statement = select(func.count()).select_from(Item)
    filters = item_search_filters(search_params)
    if filters:
        statement = statement.where(and_(*filters))
    return db.execute(statement).scalar_one()


def edit_item(
    db: Session,
    item_id: int,
    item_update: ItemUpdate,
    *,
    confirm_resub_removal: bool = False,
) -> int:
    item = get_item(db, item_id)
    if item is None:
        return 404
    check_required_fields_not_removed(item_update, ItemCreate)
    item_update = release_resub_intent_if_grade_removed(
        item,
        item_update,
        confirm_resub_removal=confirm_resub_removal,
    )
    check_valid_intent_or_status_update(
        Intent(item.intent),
        Status(item.status),
        item_update.intent,
        item_update.status,
    )
    if item_update.status == Status.SUBMITTED:
        check_status_change_to_submitted_valid(item)
    check_grade_intent_allowed(item, item_update.intent)
    check_resub_intent_has_grade(item, item_update)
    check_item_valid_after_update(item, item_update)
    perform_update(item, item_update)
    db.commit()
    db.refresh(item)
    return 303


def item_update_removes_purchase_grade(
    item: Item,
    item_update: ItemUpdate,
) -> bool:
    if item.submissions:
        return False
    update_data = item_update.to_model_kwargs()
    clears_grade = (
        item.purchase_grade is not None
        and 'purchase_grade' in update_data
        and update_data['purchase_grade'] is None
    )
    sets_not_cracked_from_purchase_to_cracked = (
        not item.cracked_from_purchase and update_data.get('cracked_from_purchase') is True
    )
    return clears_grade or sets_not_cracked_from_purchase_to_cracked


def release_resub_intent_if_grade_removed(
    item: Item,
    item_update: ItemUpdate,
    *,
    confirm_resub_removal: bool,
) -> ItemUpdate:
    if (
        item.intent != Intent.RESUB
        or item_update.intent not in (None, Intent.RESUB)
        or not item_update_removes_purchase_grade(item, item_update)
    ):
        return item_update
    check_resub_grade_removal_confirmed(item, confirmed=confirm_resub_removal)
    return ItemUpdate(**{**item_update.to_model_kwargs(), 'intent': Intent.TBD})


def perform_update(
    model: Base,
    update: SupportsModelKwargs,
) -> None:
    for key, value in update.to_model_kwargs().items():
        setattr(model, key, value)


def create_submission(
    db: Session,
    submission_summary: SubmissionCreate,
    item_ids: list[int],
) -> None:
    check_no_duplicate_items_in_submission(item_ids)
    linked_items: list[Item] = []
    for item_id in item_ids:
        linked_item = get_item(db, item_id)
        if linked_item is None:
            raise ValueError(f'Item with id {item_id} not found')
        check_intent(linked_item, desired=Intent.GRADE)
        check_status(linked_item, desired=Status.STORAGE)
        check_all_grading_records_are_cracked(linked_item)
        linked_items.append(linked_item)

    try:
        submission_summary_data = submission_summary.to_model_kwargs()
        submission = Submission(**submission_summary_data)
        db.add(submission)
        db.flush()
        grading_records = [
            GradingRecordCreate(
                item_id=i,
                submission_id=submission.id,
            )
            for i in item_ids
        ]

        for grading_record, linked_item in zip(grading_records, linked_items, strict=True):
            db.add(GradingRecord(**grading_record.to_model_kwargs()))

            # Update item to SUBMITTED
            item_update = ItemUpdate(status=Status.SUBMITTED)
            perform_update(linked_item, item_update)

        db.commit()
    except IntegrityError:
        db.rollback()
        raise SubmissionNumberConflictError from None
    except Exception:
        db.rollback()
        raise


def get_submission(
    db: Session,
    submission_id: int,
) -> Submission | None:
    return db.query(Submission).filter(Submission.id == submission_id).first()


def get_newest_submissions(
    db: Session,
    skip: int = 0,
    limit: int = 100,
) -> list[Submission]:
    return (
        db.query(
            Submission,
        )
        .order_by(Submission.submission_number.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_all_submissions(db: Session) -> list[Submission]:
    return db.query(Submission).all()


def get_total_number_of_submissions(db: Session) -> int:
    return db.query(Submission).count()


class SubmissionNotFoundError(Exception):
    pass


class SubmissionNumberConflictError(Exception):
    pass


def edit_submission_single_field(
    db: Session,
    submission_id: int,
    field: str,
    update_value: date | int | GradingCompany | None,
) -> None:
    submission = get_submission(db, submission_id)
    if submission is None:
        raise SubmissionNotFoundError
    check_valid_submission_field_update(submission, field, update_value)
    try:
        setattr(submission, field, update_value)
        db.commit()
        db.refresh(submission)
    except IntegrityError:
        db.rollback()
        raise SubmissionNumberConflictError from None


def get_grading_record(
    db: Session,
    record_id: int,
) -> GradingRecord | None:
    return db.query(GradingRecord).filter(GradingRecord.id == record_id).first()


def get_all_grading_records_for_item(
    db: Session,
    item_id: int,
) -> list[GradingRecord]:
    return db.query(GradingRecord).filter(GradingRecord.item_id == item_id).all()


def grading_record_search_filters(
    search_params: GradingRecordSearch | None,
) -> list[ColumnElement[bool]]:
    if search_params is None:
        return []
    return build_search_filters(
        search_params.model_dump(exclude_unset=True),
        GRADING_RECORD_SEARCH_MODELS,
    )


def search_for_grading_records(
    db: Session,
    search_params: GradingRecordSearch,
    *,
    before: tuple[int, int] | None = None,
    limit: int | None = None,
) -> Sequence[GradingRecord]:
    """Newest submission first, then newest record within it. before is a (submission_number,
    record id) keyset cursor: only records that sort after it are returned.
    """
    filters = grading_record_search_filters(search_params)
    if before is not None:
        filters.append(
            tuple_(Submission.submission_number, GradingRecord.id) < tuple_(*map(literal, before)),
        )
    statement = (
        select(GradingRecord)
        .join(GradingRecord.submission)
        .join(GradingRecord.original_item)
        .order_by(desc(Submission.submission_number), desc(GradingRecord.id))
        .limit(limit)
    )
    if filters:
        statement = statement.where(and_(*filters))
    return db.execute(statement).scalars().all()


def count_grading_records(db: Session, search_params: GradingRecordSearch | None = None) -> int:
    statement = (
        select(func.count())
        .select_from(GradingRecord)
        .join(GradingRecord.submission)
        .join(GradingRecord.original_item)
    )
    filters = grading_record_search_filters(search_params)
    if filters:
        statement = statement.where(and_(*filters))
    return db.execute(statement).scalar_one()


def delete_grading_record_by_id(
    db: Session,
    record_id: int,
    *,
    confirm_resub_removal: bool = False,
) -> bool:
    record = get_grading_record(db, record_id)
    if record is None:
        return False

    linked_item = get_item(db, record.item_id)
    if linked_item is None:
        raise ValueError(f'Item with id {record.item_id} not found')

    if linked_item.intent == Intent.RESUB and record.is_newest_for_item:
        check_resub_grade_removal_confirmed(linked_item, confirmed=confirm_resub_removal)
        perform_update(linked_item, ItemUpdate(intent=Intent.TBD))
    new_status = get_item_status_change_after_record_delete(linked_item)
    if new_status is not None:
        perform_update(linked_item, ItemUpdate(status=new_status))
    perform_delete_grading_record(db, record)
    db.commit()
    return True


def perform_delete_grading_record(
    db: Session,
    record: GradingRecord,
) -> None:
    db.delete(record)


def edit_grading_record(
    db: Session,
    record_id: int,
    record_update: GradingRecordUpdate,
    *,
    confirm_resub_removal: bool = False,
) -> int:
    record = get_grading_record(db, record_id)
    if record is None:
        return 404
    check_valid_grading_record_update(record, record_update)
    linked_item = get_item(db, record.item_id)
    if linked_item is None:
        raise ValueError(f'Linked item not found for item #{record.item_id}')
    check_older_record_stays_cracked(record, record_update, linked_item)

    update_data = record_update.to_model_kwargs()
    sets_not_cracked_to_cracked = not record.is_cracked and update_data.get('is_cracked') is True
    if (
        sets_not_cracked_to_cracked
        and linked_item.intent == Intent.RESUB
        and record.is_newest_for_item
    ):
        # This record was marked for a resub so prompt for confirmation
        check_resub_grade_removal_confirmed(linked_item, confirmed=confirm_resub_removal)
        perform_update(linked_item, ItemUpdate(intent=Intent.TBD))

    new_status = get_item_status_change_after_record_edit(record, update_data)
    new_intent = get_item_intent_change_after_record_edit(record, update_data, linked_item)

    if new_status == Status.SUBMITTED:
        check_item_can_return_to_submitted(linked_item)

    item_changes: dict[str, Status | Intent] = {}
    if new_status is not None:
        item_changes['status'] = new_status
    if new_intent is not None:
        item_changes['intent'] = new_intent
    perform_update(linked_item, ItemUpdate.model_validate(item_changes))

    for key, value in update_data.items():
        setattr(record, key, value)

    db.commit()
    db.refresh(record)
    return 303


def get_max_sub_number(db: Session) -> int:
    return db.scalar(select(func.max(Submission.submission_number))) or 0


def create_refund(
    db: Session,
    refund: RefundCreate,
) -> Refund:
    db_refund = Refund(**refund.to_model_kwargs())
    db.add(db_refund)
    db.commit()
    db.refresh(db_refund)
    return db_refund


def get_newest_refunds(
    db: Session,
    skip: int = 0,
    limit: int = 100,
) -> Sequence[Refund]:
    return (
        db.query(Refund)
        .order_by(
            desc(Refund.refund_date),
            desc(Refund.id),
        )
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_total_number_of_refunds(db: Session) -> int:
    return db.query(Refund).count()


def get_refund(
    db: Session,
    refund_id: int,
) -> Refund | None:
    return db.query(Refund).filter(Refund.id == refund_id).first()


def delete_refund_by_id(
    db: Session,
    refund_id: int,
) -> bool:
    refund = get_refund(db, refund_id)
    if refund is None:
        return False
    db.delete(refund)
    db.commit()
    return True


def edit_refund(
    db: Session,
    refund_id: int,
    refund_update: RefundUpdate,
) -> int:
    refund = get_refund(db, refund_id)
    if refund is None:
        return 404
    check_required_fields_not_removed(refund_update, RefundCreate)
    perform_update(refund, refund_update)
    db.commit()
    db.refresh(refund)
    return 303


def create_remuneration(
    db: Session,
    remuneration: RemunerationCreate,
) -> Remuneration:
    db_remuneration = Remuneration(**remuneration.to_model_kwargs())
    db.add(db_remuneration)
    db.commit()
    db.refresh(db_remuneration)
    return db_remuneration


def get_newest_remunerations(
    db: Session,
    skip: int = 0,
    limit: int = 100,
) -> Sequence[Remuneration]:
    return (
        db.query(Remuneration)
        .order_by(
            desc(Remuneration.remuneration_date),
            desc(Remuneration.id),
        )
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_total_number_of_remunerations(db: Session) -> int:
    return db.query(Remuneration).count()


def get_remuneration(
    db: Session,
    remuneration_id: int,
) -> Remuneration | None:
    return db.query(Remuneration).filter(Remuneration.id == remuneration_id).first()


def delete_remuneration_by_id(
    db: Session,
    remuneration_id: int,
) -> bool:
    remuneration = get_remuneration(db, remuneration_id)
    if remuneration is None:
        return False
    db.delete(remuneration)
    db.commit()
    return True


def edit_remuneration(
    db: Session,
    remuneration_id: int,
    remuneration_update: RemunerationUpdate,
) -> int:
    remuneration = get_remuneration(db, remuneration_id)
    if remuneration is None:
        return 404
    check_required_fields_not_removed(remuneration_update, RemunerationCreate)
    perform_update(remuneration, remuneration_update)
    db.commit()
    db.refresh(remuneration)
    return 303


def create_expense(
    db: Session,
    expense: ExpenseCreate,
) -> Expense:
    db_expense = Expense(**expense.to_model_kwargs())
    db.add(db_expense)
    db.commit()
    db.refresh(db_expense)
    return db_expense


def get_newest_expenses(
    db: Session,
    skip: int = 0,
    limit: int = 100,
) -> Sequence[Expense]:
    return (
        db.query(Expense)
        .order_by(
            desc(Expense.expense_date),
            desc(Expense.id),
        )
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_total_number_of_expenses(db: Session) -> int:
    return db.query(Expense).count()


def get_expense(
    db: Session,
    expense_id: int,
) -> Expense | None:
    return db.query(Expense).filter(Expense.id == expense_id).first()


def delete_expense_by_id(
    db: Session,
    expense_id: int,
) -> bool:
    expense = get_expense(db, expense_id)
    if expense is None:
        return False
    db.delete(expense)
    db.commit()
    return True


def edit_expense(
    db: Session,
    expense_id: int,
    expense_update: ExpenseUpdate,
) -> int:
    expense = get_expense(db, expense_id)
    if expense is None:
        return 404
    check_required_fields_not_removed(expense_update, ExpenseCreate)
    perform_update(expense, expense_update)
    db.commit()
    db.refresh(expense)
    return 303
