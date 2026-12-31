from collections import Counter
from collections.abc import Sequence
from datetime import date
from typing import Any

from pydantic import BaseModel
from sqlalchemy import (
    Select,
    case,
    desc,
    extract,
    func,
    literal,
    select,
    tuple_,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import (
    InstrumentedAttribute,
    Session,
)
from sqlalchemy.sql.elements import ColumnElement

from .analytics import PurchaseGroup, SalesTotals, SetProfits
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


def _create[M: Base](db: Session, model: type[M], data: SupportsModelKwargs) -> M:
    record = model(**data.to_model_kwargs())
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def _get_page[M: Base](
    db: Session,
    model: type[M],
    skip: int,
    limit: int,
    *order_by: ColumnElement[Any],
) -> list[M]:
    return db.query(model).order_by(*order_by).offset(skip).limit(limit).all()


def _count(db: Session, model: type[Base]) -> int:
    return db.query(model).count()


def _edit(
    db: Session,
    record: Base | None,
    update: SupportsModelKwargs,
    create_schema: type[BaseModel],
) -> int:
    if record is None:
        return 404
    check_required_fields_not_removed(update, create_schema)
    perform_update(record, update)
    db.commit()
    db.refresh(record)
    return 303


def _delete(db: Session, record: Base | None) -> bool:
    if record is None:
        return False
    db.delete(record)
    db.commit()
    return True


def create_item(
    db: Session,
    item: ItemCreate,
) -> Item:
    check_new_item_not_submitted(item)
    check_new_item_resub_has_grade(item)
    return _create(db, Item, item)


def get_item(
    db: Session,
    item_id: int,
) -> Item | None:
    return db.get(Item, item_id)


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
    statement = statement.where(*filters)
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


def _get_monthly_sums(
    db: Session,
    date_column: InstrumentedAttribute[Any],
    sums: Select[Any],
) -> dict[date, list[int]]:
    """Runs sums once per month of date_column, keyed by the month's first day"""
    year = extract('year', date_column)
    month = extract('month', date_column)
    statement = sums.add_columns(year, month).where(date_column.is_not(None)).group_by(year, month)
    return {date(y, m, 1): list(map(int, row)) for *row, y, m in db.execute(statement)}


def get_monthly_purchases(db: Session) -> dict[date, int]:
    """Purchase price + import fee of the items bought in each month, keyed by its first day"""
    sums = select(func.sum(Item.purchase_price_for_totals + Item.import_fee))
    monthly_sums = _get_monthly_sums(db, Item.purchase_date, sums)
    return {month: total for month, (total,) in monthly_sums.items()}


def get_purchase_groups(db: Session) -> list[PurchaseGroup]:
    """The amount is purchase price + import fee"""
    year = extract('year', Item.purchase_date)
    amount = func.sum(Item.purchase_price_for_totals + Item.import_fee)
    keys = (year, Item.set_name, Item.language)
    purchase_keys = (Item.status, Item.object_variant, Item.route)
    statement = select(*keys, func.count(), amount, *purchase_keys).group_by(
        *keys,
        *purchase_keys,
    )
    return [PurchaseGroup(*row) for row in db.execute(statement)]


def get_profits_by_set(db: Session) -> list[SetProfits]:
    """Net profit, total cost and number of the sold items, per set and language"""
    statement = (
        select(
            Item.set_name,
            Item.language,
            func.sum(Item.net_jpy),
            func.sum(Item.total_cost),
            func.count(),
        )
        .where(Item.net_jpy.is_not(None))
        .group_by(Item.set_name, Item.language)
    )
    return [SetProfits(*row) for row in db.execute(statement)]


def get_monthly_sales(db: Session) -> dict[date, SalesTotals]:
    """Return and net profit of the items sold in each month, keyed by its first day"""
    sums = select(func.sum(Item.return_jpy), func.sum(Item.net_jpy)).where(
        Item.return_jpy.is_not(None),
    )
    monthly_sums = _get_monthly_sums(db, Item.sale_date, sums)
    return {
        month: SalesTotals(return_jpy=return_jpy, net_jpy=net_jpy)
        for month, (return_jpy, net_jpy) in monthly_sums.items()
    }


def get_monthly_grading_fees(db: Session) -> dict[date, int]:
    """
    Grading fees of the submissions returned in each month, keyed by its first day. Submissions
    without a return date are left out.
    """
    sums = (
        select(func.sum(GradingRecord.grading_fee))
        .join(GradingRecord.submission)
        .where(GradingRecord.grading_fee.is_not(None))
    )
    monthly_sums = _get_monthly_sums(db, Submission.return_date, sums)
    return {month: total for month, (total,) in monthly_sums.items()}


def get_monthly_misc(db: Session) -> dict[date, int]:
    """Remunerations minus refunds and expenses in each month, keyed by its first day"""
    totals: Counter[date] = Counter()
    for date_column, amount in (
        (Remuneration.remuneration_date, Remuneration.remuneration_amount_jpy),
        (Refund.refund_date, -Refund.refund_amount_jpy),
        (Expense.expense_date, -Expense.cost_jpy),
    ):
        monthly_sums = _get_monthly_sums(db, date_column, select(func.sum(amount)))
        totals.update({month: total for month, (total,) in monthly_sums.items()})
    return dict(totals)


def delete_item_by_id(
    db: Session,
    item_id: int,
) -> bool:
    return _delete(db, get_item(db, item_id))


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
    statement = statement.where(*filters)
    return db.execute(statement).scalars().all()


def count_items(db: Session, search_params: ItemSearch | None = None) -> int:
    statement = select(func.count()).select_from(Item)
    filters = item_search_filters(search_params)
    statement = statement.where(*filters)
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
    return db.get(Submission, submission_id)


def get_newest_submissions(
    db: Session,
    skip: int = 0,
    limit: int = 100,
) -> list[Submission]:
    return _get_page(db, Submission, skip, limit, desc(Submission.submission_number))


def get_all_submissions(db: Session) -> list[Submission]:
    return db.query(Submission).all()


def get_total_number_of_submissions(db: Session) -> int:
    return _count(db, Submission)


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
    return db.get(GradingRecord, record_id)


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
    statement = statement.where(*filters)
    return db.execute(statement).scalars().all()


def count_grading_records(db: Session, search_params: GradingRecordSearch | None = None) -> int:
    statement = (
        select(func.count())
        .select_from(GradingRecord)
        .join(GradingRecord.submission)
        .join(GradingRecord.original_item)
    )
    filters = grading_record_search_filters(search_params)
    statement = statement.where(*filters)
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
    db.delete(record)
    db.commit()
    return True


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
    return _create(db, Refund, refund)


def get_newest_refunds(
    db: Session,
    skip: int = 0,
    limit: int = 100,
) -> Sequence[Refund]:
    return _get_page(db, Refund, skip, limit, desc(Refund.refund_date), desc(Refund.id))


def get_total_number_of_refunds(db: Session) -> int:
    return _count(db, Refund)


def get_refund(
    db: Session,
    refund_id: int,
) -> Refund | None:
    return db.get(Refund, refund_id)


def delete_refund_by_id(
    db: Session,
    refund_id: int,
) -> bool:
    return _delete(db, get_refund(db, refund_id))


def edit_refund(
    db: Session,
    refund_id: int,
    refund_update: RefundUpdate,
) -> int:
    return _edit(db, get_refund(db, refund_id), refund_update, RefundCreate)


def create_remuneration(
    db: Session,
    remuneration: RemunerationCreate,
) -> Remuneration:
    return _create(db, Remuneration, remuneration)


def get_newest_remunerations(
    db: Session,
    skip: int = 0,
    limit: int = 100,
) -> Sequence[Remuneration]:
    return _get_page(
        db, Remuneration, skip, limit, desc(Remuneration.remuneration_date), desc(Remuneration.id)
    )


def get_total_number_of_remunerations(db: Session) -> int:
    return _count(db, Remuneration)


def get_remuneration(
    db: Session,
    remuneration_id: int,
) -> Remuneration | None:
    return db.get(Remuneration, remuneration_id)


def delete_remuneration_by_id(
    db: Session,
    remuneration_id: int,
) -> bool:
    return _delete(db, get_remuneration(db, remuneration_id))


def edit_remuneration(
    db: Session,
    remuneration_id: int,
    remuneration_update: RemunerationUpdate,
) -> int:
    return _edit(
        db, get_remuneration(db, remuneration_id), remuneration_update, RemunerationCreate
    )


def create_expense(
    db: Session,
    expense: ExpenseCreate,
) -> Expense:
    return _create(db, Expense, expense)


def get_newest_expenses(
    db: Session,
    skip: int = 0,
    limit: int = 100,
) -> Sequence[Expense]:
    return _get_page(db, Expense, skip, limit, desc(Expense.expense_date), desc(Expense.id))


def get_total_number_of_expenses(db: Session) -> int:
    return _count(db, Expense)


def get_expense(
    db: Session,
    expense_id: int,
) -> Expense | None:
    return db.get(Expense, expense_id)


def delete_expense_by_id(
    db: Session,
    expense_id: int,
) -> bool:
    return _delete(db, get_expense(db, expense_id))


def edit_expense(
    db: Session,
    expense_id: int,
    expense_update: ExpenseUpdate,
) -> int:
    return _edit(db, get_expense(db, expense_id), expense_update, ExpenseCreate)
