import os
from collections.abc import Sequence
from dataclasses import asdict
from datetime import date
from typing import (
    Annotated,
    TypedDict,
)
from urllib.parse import urlencode

from fastapi import (
    APIRouter,
    Depends,
    Form,
    HTTPException,
    Query,
    Request,
)
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
)
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from starlette.responses import Response

from .analytics import (
    Period,
    build_era_profits,
    build_period_totals,
    build_purchase_breakdowns,
    build_yearly_era_amounts,
)
from .crud import (
    SubmissionNotFoundError,
    SubmissionNumberConflictError,
    count_grading_records,
    count_items,
    create_expense,
    create_item,
    create_refund,
    create_remuneration,
    create_submission,
    delete_expense_by_id,
    delete_grading_record_by_id,
    delete_item_by_id,
    delete_refund_by_id,
    delete_remuneration_by_id,
    edit_expense,
    edit_grading_record,
    edit_item,
    edit_refund,
    edit_remuneration,
    edit_submission_single_field,
    get_all_submissions,
    get_expense,
    get_grading_record,
    get_item,
    get_item_totals,
    get_max_sub_number,
    get_monthly_grading_fees,
    get_monthly_misc,
    get_monthly_purchases,
    get_monthly_sales,
    get_newest_expenses,
    get_newest_refunds,
    get_newest_remunerations,
    get_newest_submissions,
    get_profits_by_set,
    get_purchase_groups,
    get_refund,
    get_remuneration,
    get_total_number_of_expenses,
    get_total_number_of_refunds,
    get_total_number_of_remunerations,
    get_total_number_of_submissions,
    search_for_grading_records,
    search_for_items,
)
from .database import get_db
from .eras import Era
from .errors import InvalidFieldsError
from .helper_types import E
from .item_enums import (
    Category,
    ExpenseSource,
    ExpenseVariant,
    GradingCompany,
    Intent,
    Language,
    ListingType,
    ObjectVariant,
    Qualifier,
    RefundReason,
    RemunerationSource,
    SaleCurrency,
    SellingPlatform,
    Status,
)
from .models import (
    GradingRecord,
    Item,
)
from .parsers import parse_submission_update_field
from .schemas import (
    ExpenseCreate,
    ExpenseUpdate,
    GradingRecordSearch,
    GradingRecordUpdate,
    ItemCreate,
    ItemForSubmissionForm,
    ItemSearch,
    ItemUpdate,
    RefundCreate,
    RefundUpdate,
    RemunerationCreate,
    RemunerationUpdate,
    SearchBase,
    SubmissionCreate,
)
from .sprites import find_pokemon
from .totals import sum_submission_totals

templates = Jinja2Templates(directory='templates')
templates.env.globals['DEV_MODE'] = os.getenv('DEV_MODE') == '1'
router = APIRouter()
DbSession = Annotated[Session, Depends(get_db)]

DEFAULT_ANALYTICS_COLUMNS = 12
MAX_ANALYTICS_COLUMNS = 120


class AnalyticsData(TypedDict):
    labels: list[str]
    purchases: list[int]
    sales: list[int]
    profit_on_sales: list[int]
    profit_loss: list[int]
    grading_fees: list[int]
    profit_loss_after_fees: list[int]
    misc: list[int]


def search_params_from_query(
    request: Request,
    search_model: type[SearchBase],
) -> dict[str, object]:
    params: dict[str, object] = {
        key: value
        for key, value in request.query_params.items()
        if key in search_model.model_fields
    }
    if 'qualifiers' in params:
        params['qualifiers'] = request.query_params.getlist('qualifiers')
    return params


def item_search_from_query(request: Request) -> ItemSearch:
    return ItemSearch.model_validate(search_params_from_query(request, ItemSearch))


def grading_record_search_from_query(request: Request) -> GradingRecordSearch:
    return GradingRecordSearch.model_validate(
        search_params_from_query(request, GradingRecordSearch),
    )


SearchQuery = Annotated[ItemSearch, Depends(item_search_from_query)]
GradingRecordSearchQuery = Annotated[
    GradingRecordSearch,
    Depends(grading_record_search_from_query),
]


TABLE_CHUNK_SIZE = 200
# submitted tells the page to discard the add submission draft, so links must not repeat it
NON_SEARCH_PARAMS = ('before_id', 'before_sub', 'submitted')


def page_query_params(request: Request) -> list[tuple[str, str]]:
    """The request's query without its cursor or one-off flags, i.e. the page's own search"""
    return [(k, v) for k, v in request.query_params.multi_items() if k not in NON_SEARCH_PARAMS]


def next_rows_url(path: str, request: Request, cursor: dict[str, int] | None) -> str | None:
    if cursor is None:
        return None
    return f'{path}?{urlencode([*page_query_params(request), *cursor.items()])}'


def next_rows_headers(next_url: str | None) -> dict[str, str] | None:
    return {'X-Next-Url': next_url} if next_url is not None else None


def load_items_chunk(
    db: Session,
    search_data: ItemSearch,
    before_id: int | None = None,
) -> tuple[Sequence[Item], dict[str, int] | None]:
    """Returns one chunk of items and the cursor of the next chunk (None if this is the last)"""
    items = search_for_items(db, search_data, before_id=before_id, limit=TABLE_CHUNK_SIZE + 1)
    if len(items) <= TABLE_CHUNK_SIZE:
        return items, None
    items = items[:TABLE_CHUNK_SIZE]
    return items, {'before_id': items[-1].id}


def load_grading_records_chunk(
    db: Session,
    search_data: GradingRecordSearch,
    before: tuple[int, int] | None = None,
) -> tuple[Sequence[GradingRecord], GradingRecord | None]:
    """Returns one chunk of records and the first record of the next chunk (None if this is the
    last), which the chunk's last row needs to tell whether it ends its submission
    """
    records = search_for_grading_records(
        db,
        search_data,
        before=before,
        limit=TABLE_CHUNK_SIZE + 1,
    )
    if len(records) <= TABLE_CHUNK_SIZE:
        return records, None
    return records[:TABLE_CHUNK_SIZE], records[TABLE_CHUNK_SIZE]


def grading_records_cursor(
    records: Sequence[GradingRecord],
    following_record: GradingRecord | None,
) -> dict[str, int] | None:
    if following_record is None:
        return None
    return {'before_sub': records[-1].submission_number, 'before_id': records[-1].id}


def items_view_url(return_query: str) -> str:
    return f'/items_view?{return_query}' if return_query else '/items_view'


def grading_records_view_url(return_query: str) -> str:
    return f'/grading_records_view?{return_query}' if return_query else '/grading_records_view'


@router.get('/', response_class=HTMLResponse)
def read_root(request: Request) -> Response:
    return templates.TemplateResponse(request, 'index.html')


@router.get('/items_view', response_class=HTMLResponse)
def view_items(
    request: Request,
    db: DbSession,
    search_data: SearchQuery,
    selection_mode: bool = False,
) -> Response:
    items, cursor = load_items_chunk(db, search_data)
    return templates.TemplateResponse(
        request,
        'items_view.html',
        {
            'items': items,
            'next_url': next_rows_url('/items_rows', request, cursor),
            'totals': get_item_totals(db, search_data),
            'form_data': search_data,
            'qualifier_enum': Qualifier,
            'category_enum': Category,
            'language_enum': Language,
            'status_enum': Status,
            'intent_enum': Intent,
            'grading_company_enum': GradingCompany,
            'list_type_enum': ListingType,
            'selling_platform_enum': SellingPlatform,
            'object_variant_enum': ObjectVariant,
            'num_results': count_items(db, search_data),
            'selection_mode': selection_mode,
        },
    )


@router.get('/items_rows', response_class=HTMLResponse)
def items_rows(
    request: Request,
    db: DbSession,
    search_data: SearchQuery,
    before_id: int,
    selection_mode: bool = False,
) -> Response:
    items, cursor = load_items_chunk(db, search_data, before_id)
    return templates.TemplateResponse(
        request,
        'items/_item_rows.html',
        {
            'items': items,
            'return_query': urlencode(page_query_params(request)),
            'selection_mode': selection_mode,
        },
        headers=next_rows_headers(next_rows_url('/items_rows', request, cursor)),
    )


@router.get('/item_details/{item_id}', response_class=HTMLResponse)
def item_details(request: Request, db: DbSession, item_id: int) -> Response:
    item = get_item(db, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail='Item not found')
    return templates.TemplateResponse(request, 'items/_item_details.html', {'item': item})


@router.get('/add_item', response_class=HTMLResponse)
def show_add_item_form(request: Request) -> Response:
    return templates.TemplateResponse(
        request,
        'add_item.html',
        {
            'qualifier_enum': Qualifier,
            'category_enum': Category,
            'language_enum': Language,
            'status_enum': Status,
            'intent_enum': Intent,
            'grading_company_enum': GradingCompany,
            'list_type_enum': ListingType,
            'selling_platform_enum': SellingPlatform,
            'object_variant_enum': ObjectVariant,
        },
    )


@router.post('/add_item')
def submit_add_item_form(
    item: Annotated[ItemCreate, Form()],
    db: DbSession,
) -> RedirectResponse:
    create_item(db, item)
    return RedirectResponse(url='/items_view', status_code=303)


@router.get('/delete/{item_id}')
def delete_item(
    item_id: int,
    db: DbSession,
    return_query: str = '',
) -> RedirectResponse:
    success = delete_item_by_id(db, item_id)
    if not success:
        raise HTTPException(status_code=404, detail='Item not found')
    return RedirectResponse(url=items_view_url(return_query), status_code=303)


@router.get('/edit/{item_id}', response_class=HTMLResponse)
def open_edit_item_form(
    item_id: int,
    request: Request,
    db: DbSession,
    return_query: str = '',
) -> Response:
    item = get_item(db, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail='Item not found')
    return templates.TemplateResponse(
        request,
        'edit_item.html',
        {
            'item': item,
            'return_query': return_query,
            'items_view_url': items_view_url(return_query),
            'qualifier_enum': Qualifier,
            'category_enum': Category,
            'language_enum': Language,
            'status_enum': Status,
            'intent_enum': Intent,
            'grading_company_enum': GradingCompany,
            'list_type_enum': ListingType,
            'selling_platform_enum': SellingPlatform,
            'object_variant_enum': ObjectVariant,
        },
    )


@router.post('/edit/{item_id}')
def submit_edit_item(
    item_id: int,
    request: Request,
    edit_params: Annotated[ItemUpdate, Form()],
    db: DbSession,
    confirm_resub_removal: bool = False,
    return_query: str = '',
) -> Response:
    try:
        edit_result = edit_item(
            db,
            item_id,
            edit_params,
            confirm_resub_removal=confirm_resub_removal,
        )
    except ValueError as e:
        item = get_item(db, item_id)
        if item is None:
            raise HTTPException(status_code=404, detail='Item not found') from None
        form_values = {f: getattr(item, f) for f in ItemUpdate.model_fields}
        form_values.update(edit_params.to_model_kwargs())
        return templates.TemplateResponse(
            request,
            'edit_item.html',
            {
                'item': item,
                'return_query': return_query,
                'items_view_url': items_view_url(return_query),
                'form_values': form_values,
                'invalid_fields': e.fields if isinstance(e, InvalidFieldsError) else (),
                'qualifier_enum': Qualifier,
                'category_enum': Category,
                'language_enum': Language,
                'status_enum': Status,
                'intent_enum': Intent,
                'grading_company_enum': GradingCompany,
                'list_type_enum': ListingType,
                'selling_platform_enum': SellingPlatform,
                'object_variant_enum': ObjectVariant,
                'error_message': str(e),
            },
        )
    return RedirectResponse(items_view_url(return_query), status_code=edit_result)


@router.get('/submissions_summary_view', response_class=HTMLResponse)
def view_submissions_summary(
    request: Request,
    db: DbSession,
    show_limit: int = 500,
    skip: int = 0,
) -> Response:
    show_limit = max(1, min(show_limit, 5000))
    num_results = get_total_number_of_submissions(db)
    submissions = get_newest_submissions(db, skip=skip, limit=show_limit)
    totals = sum_submission_totals(get_all_submissions(db))
    prev_url, next_url = generate_page_urls(
        request=request,
        skip=skip,
        show_limit=show_limit,
        num_results=num_results,
    )
    return templates.TemplateResponse(
        request,
        'submissions_summary_view.html',
        {
            'submission_summaries': submissions,
            'totals': totals,
            'num_results': num_results,
            'show_limit': show_limit,
            'prev_url': prev_url,
            'next_url': next_url,
            'grading_company_enum': GradingCompany,
        },
    )


class SubmissionTableUpdatePayload(TypedDict, total=False):
    submission_id: int
    field: str
    value: str


@router.post('/submissions_summary_edit')
def update_submission_summary_field(
    db: DbSession,
    payload: SubmissionTableUpdatePayload,
) -> JSONResponse:
    submission_id = payload['submission_id']
    field = payload['field']
    update_value = parse_submission_update_field(field, payload['value'])

    try:
        edit_submission_single_field(db, submission_id, field, update_value)
        return JSONResponse(
            status_code=200,
            content={'success': True},
        )
    except ValueError as v:
        return JSONResponse(
            status_code=422,
            content={
                'success': False,
                'error_message': str(v),
            },
        )
    except SubmissionNotFoundError:
        return JSONResponse(
            status_code=404,
            content={
                'success': False,
                'error_message': 'Submission not found',
            },
        )
    except SubmissionNumberConflictError:
        return JSONResponse(
            status_code=409,
            content={
                'success': False,
                'error_message': 'Provided submission number is already in use or is negative',
            },
        )


@router.get('/grading_records_view', response_class=HTMLResponse)
def view_grading_records(
    request: Request,
    db: DbSession,
    search_data: GradingRecordSearchQuery,
) -> Response:
    records, following_record = load_grading_records_chunk(db, search_data)
    cursor = grading_records_cursor(records, following_record)
    return templates.TemplateResponse(
        request,
        'grading_records_view.html',
        {
            'records': records,
            'following_record': following_record,
            'next_url': next_rows_url('/grading_records_rows', request, cursor),
            'return_query': urlencode(page_query_params(request)),
            'form_data': search_data,
            'qualifier_enum': Qualifier,
            'category_enum': Category,
            'language_enum': Language,
            'grading_company_enum': GradingCompany,
            'num_results': count_grading_records(db, search_data),
        },
    )


@router.get('/grading_records_rows', response_class=HTMLResponse)
def grading_records_rows(
    request: Request,
    db: DbSession,
    search_data: GradingRecordSearchQuery,
    before_sub: int,
    before_id: int,
) -> Response:
    records, following_record = load_grading_records_chunk(
        db,
        search_data,
        (before_sub, before_id),
    )
    cursor = grading_records_cursor(records, following_record)
    return templates.TemplateResponse(
        request,
        'grading_records/_record_rows.html',
        {
            'records': records,
            'following_record': following_record,
            'return_query': urlencode(page_query_params(request)),
        },
        headers=next_rows_headers(next_rows_url('/grading_records_rows', request, cursor)),
    )


@router.get('/add_submission', response_class=HTMLResponse)
def show_add_submission_form(
    request: Request,
    db: DbSession,
) -> Response:
    current_max_sub_number = get_max_sub_number(db)
    return templates.TemplateResponse(
        request,
        'add_submission.html',
        {
            'next_new_sub_num': current_max_sub_number + 1,
            'grading_company_enum': GradingCompany,
        },
    )


@router.post('/add_submission')
def submit_add_submission_form(
    request: Request,
    db: DbSession,
    submission_number: Annotated[int, Form()],
    submission_company: Annotated[str, Form()],
    submission_date: Annotated[str, Form()],
    item_ids: Annotated[list[int], Form()],
) -> Response:
    parsed_date = None if submission_date == '' else date.fromisoformat(submission_date)
    submission_summary = SubmissionCreate(
        submission_number=submission_number,
        submission_company=GradingCompany[submission_company],
        submission_date=parsed_date,
        return_date=None,
        break_even_date=None,
    )
    try:
        create_submission(db, submission_summary, item_ids)
    except (ValueError, SubmissionNumberConflictError) as e:
        error_message = (
            f'Submission number {submission_number} is not valid'
            if isinstance(e, SubmissionNumberConflictError)
            else str(e)
        )
        return templates.TemplateResponse(
            request,
            'add_submission.html',
            {
                'item_ids': item_ids,
                'submission_number': submission_number,
                'submission_company': submission_company,
                'grading_company_enum': GradingCompany,
                'error_message': error_message,
            },
        )
    return RedirectResponse(url='/grading_records_view?submitted=1', status_code=303)


@router.get('/items_lookup', response_class=HTMLResponse)
def items_lookup(
    request: Request,
    db: DbSession,
    search_data: SearchQuery,
    show_limit: int = 100,
    skip: int = 0,
    selection_mode: bool = True,
) -> Response:
    if search_data.status is None:
        search_data.status = Status.STORAGE
    if search_data.intent is None:
        search_data.intent = Intent.GRADE

    items = search_for_items(db, search_data)
    num_results = len(items)
    items = slice_items(items, skip, show_limit)
    prev_url, next_url = generate_page_urls(
        request=request,
        skip=skip,
        show_limit=show_limit,
        num_results=num_results,
    )
    return templates.TemplateResponse(
        request,
        'items_lookup.html',
        {
            'items': items,
            'form_data': search_data,
            'qualifier_enum': Qualifier,
            'category_enum': Category,
            'language_enum': Language,
            'status_enum': Status,
            'intent_enum': Intent,
            'grading_company_enum': GradingCompany,
            'list_type_enum': ListingType,
            'selling_platform_enum': SellingPlatform,
            'object_variant_enum': ObjectVariant,
            'show_limit': show_limit,
            'prev_url': prev_url,
            'next_url': next_url,
            'num_results': num_results,
            'selection_mode': selection_mode,
        },
    )


@router.get('/item_info_for_submission_form/{item_id}')
def get_item_info_for_submission_form(
    item_id: int,
    db: DbSession,
) -> ItemForSubmissionForm:
    item = get_item(db, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail='Item not found')
    return ItemForSubmissionForm(
        name=item.name,
        set_name=item.set_name,
        category=item.category.name.replace('_', ' ').title(),
        language=item.language.name.replace('_', ' ').title(),
        intent=item.intent.name.replace('_', ' ').title(),
        purchase_date=item.purchase_date,
        purchase_price=item.purchase_price,
        status=item.status.name.replace('_', ' ').title(),
        qualifiers=[q.name.replace('_', ' ').title() for q in item.qualifiers],
        details=item.details,
    )


@router.get('/grading_record_delete/{grading_record_id}')
def delete_submission_item(
    grading_record_id: int,
    db: DbSession,
    confirm_resub_removal: bool = False,
    return_query: str = '',
) -> RedirectResponse:
    try:
        success = delete_grading_record_by_id(
            db,
            grading_record_id,
            confirm_resub_removal=confirm_resub_removal,
        )
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
    if not success:
        raise HTTPException(status_code=404, detail='Grading record not found')
    return RedirectResponse(url=grading_records_view_url(return_query), status_code=303)


@router.get('/grading_record_edit/{grading_record_id}', response_class=HTMLResponse)
def open_edit_grading_record_form(
    grading_record_id: int,
    request: Request,
    db: DbSession,
    return_query: str = '',
) -> Response:
    record = get_grading_record(db, grading_record_id)
    if record is None:
        raise HTTPException(status_code=404, detail='Grading_record not found')
    return templates.TemplateResponse(
        request,
        'edit_grading_record.html',
        {
            'record': record,
            'return_query': return_query,
            'grading_records_view_url': grading_records_view_url(return_query),
            'grading_company_enum': GradingCompany,
        },
    )


@router.post('/grading_record_edit/{grading_record_id}')
def submit_edit_grading_record(
    grading_record_id: int,
    request: Request,
    edit_params: Annotated[GradingRecordUpdate, Form()],
    db: DbSession,
    confirm_resub_removal: bool = False,
    return_query: str = '',
) -> Response:
    try:
        edit_result = edit_grading_record(
            db,
            grading_record_id,
            edit_params,
            confirm_resub_removal=confirm_resub_removal,
        )
    except ValueError as e:
        record = get_grading_record(db, grading_record_id)
        if record is None:
            raise HTTPException(status_code=404, detail='Grading_record not found') from None
        return templates.TemplateResponse(
            request,
            'edit_grading_record.html',
            {
                'record': record,
                'return_query': return_query,
                'grading_records_view_url': grading_records_view_url(return_query),
                'grading_company_enum': GradingCompany,
                'error_message': str(e),
            },
        )
    return RedirectResponse(grading_records_view_url(return_query), status_code=edit_result)


@router.get('/refunds_view', response_class=HTMLResponse)
def view_refunds(
    request: Request,
    db: DbSession,
    show_limit: int = 500,
    skip: int = 0,
) -> Response:
    show_limit = max(1, min(show_limit, 5000))
    skip = max(0, skip)
    num_results = get_total_number_of_refunds(db)
    refunds = get_newest_refunds(db, skip=skip, limit=show_limit)
    prev_url, next_url = generate_page_urls(
        request=request,
        skip=skip,
        show_limit=show_limit,
        num_results=num_results,
    )
    return templates.TemplateResponse(
        request,
        'refunds_view.html',
        {
            'refunds': refunds,
            'show_limit': show_limit,
            'prev_url': prev_url,
            'next_url': next_url,
        },
    )


@router.get('/add_refund', response_class=HTMLResponse)
def show_add_refund_form(request: Request) -> Response:
    return templates.TemplateResponse(
        request,
        'add_refund.html',
        {'refund_reason_enum': RefundReason},
    )


@router.post('/add_refund')
def submit_add_refund_form(
    refund: Annotated[RefundCreate, Form()],
    db: DbSession,
) -> RedirectResponse:
    create_refund(db, refund)
    return RedirectResponse(url='/', status_code=303)


@router.get('/refund_delete/{refund_id}')
def delete_refund(
    refund_id: int,
    db: DbSession,
) -> RedirectResponse:
    success = delete_refund_by_id(db, refund_id)
    if not success:
        raise HTTPException(status_code=404, detail='Refund not found')
    return RedirectResponse(url='/refunds_view', status_code=303)


@router.get('/refund_edit/{refund_id}', response_class=HTMLResponse)
def open_edit_refund_form(
    refund_id: int,
    request: Request,
    db: DbSession,
) -> Response:
    refund = get_refund(db, refund_id)
    if refund is None:
        raise HTTPException(status_code=404, detail='Refund not found')
    return templates.TemplateResponse(
        request,
        'edit_refund.html',
        {
            'refund': refund,
            'refund_reason_enum': RefundReason,
        },
    )


@router.post('/refund_edit/{refund_id}')
def submit_edit_refund(
    refund_id: int,
    request: Request,
    edit_params: Annotated[RefundUpdate, Form()],
    db: DbSession,
) -> Response:
    try:
        edit_result = edit_refund(db, refund_id, edit_params)
    except ValueError as e:
        refund = get_refund(db, refund_id)
        if refund is None:
            raise HTTPException(status_code=404, detail='Refund not found') from None
        return templates.TemplateResponse(
            request,
            'edit_refund.html',
            {
                'refund': refund,
                'refund_reason_enum': RefundReason,
                'error_message': str(e),
            },
        )
    return RedirectResponse('/refunds_view', status_code=edit_result)


@router.get('/remunerations_view', response_class=HTMLResponse)
def view_remunerations(
    request: Request,
    db: DbSession,
    show_limit: int = 500,
    skip: int = 0,
) -> Response:
    show_limit = max(1, min(show_limit, 5000))
    skip = max(0, skip)
    num_results = get_total_number_of_remunerations(db)
    remunerations = get_newest_remunerations(db, skip=skip, limit=show_limit)
    prev_url, next_url = generate_page_urls(
        request=request,
        skip=skip,
        show_limit=show_limit,
        num_results=num_results,
    )
    return templates.TemplateResponse(
        request,
        'remunerations_view.html',
        {
            'remunerations': remunerations,
            'show_limit': show_limit,
            'prev_url': prev_url,
            'next_url': next_url,
        },
    )


@router.get('/add_remuneration', response_class=HTMLResponse)
def show_add_remuneration_form(request: Request) -> Response:
    return templates.TemplateResponse(
        request,
        'add_remuneration.html',
        {'remuneration_source_enum': RemunerationSource},
    )


@router.post('/add_remuneration')
def submit_add_remuneration_form(
    remuneration: Annotated[RemunerationCreate, Form()],
    db: DbSession,
) -> RedirectResponse:
    create_remuneration(db, remuneration)
    return RedirectResponse(url='/', status_code=303)


@router.get('/remuneration_delete/{remuneration_id}')
def delete_remuneration(
    remuneration_id: int,
    db: DbSession,
) -> RedirectResponse:
    success = delete_remuneration_by_id(db, remuneration_id)
    if not success:
        raise HTTPException(status_code=404, detail='Remuneration not found')
    return RedirectResponse(url='/remunerations_view', status_code=303)


@router.get('/remuneration_edit/{remuneration_id}', response_class=HTMLResponse)
def open_edit_remuneration_form(
    remuneration_id: int,
    request: Request,
    db: DbSession,
) -> Response:
    remuneration = get_remuneration(db, remuneration_id)
    if remuneration is None:
        raise HTTPException(status_code=404, detail='Remuneration not found')
    return templates.TemplateResponse(
        request,
        'edit_remuneration.html',
        {
            'remuneration': remuneration,
            'remuneration_source_enum': RemunerationSource,
        },
    )


@router.post('/remuneration_edit/{remuneration_id}')
def submit_edit_remuneration(
    remuneration_id: int,
    request: Request,
    edit_params: Annotated[RemunerationUpdate, Form()],
    db: DbSession,
) -> Response:
    try:
        edit_result = edit_remuneration(db, remuneration_id, edit_params)
    except ValueError as e:
        remuneration = get_remuneration(db, remuneration_id)
        if remuneration is None:
            raise HTTPException(status_code=404, detail='Remuneration not found') from None
        return templates.TemplateResponse(
            request,
            'edit_remuneration.html',
            {
                'remuneration': remuneration,
                'remuneration_source_enum': RemunerationSource,
                'error_message': str(e),
            },
        )
    return RedirectResponse('/remunerations_view', status_code=edit_result)


@router.get('/expenses_view', response_class=HTMLResponse)
def view_expenses(
    request: Request,
    db: DbSession,
    show_limit: int = 500,
    skip: int = 0,
) -> Response:
    show_limit = max(1, min(show_limit, 5000))
    skip = max(0, skip)
    num_results = get_total_number_of_expenses(db)
    expenses = get_newest_expenses(db, skip=skip, limit=show_limit)
    prev_url, next_url = generate_page_urls(
        request=request,
        skip=skip,
        show_limit=show_limit,
        num_results=num_results,
    )
    return templates.TemplateResponse(
        request,
        'expenses_view.html',
        {
            'expenses': expenses,
            'show_limit': show_limit,
            'prev_url': prev_url,
            'next_url': next_url,
        },
    )


@router.get('/add_expense', response_class=HTMLResponse)
def show_add_expense_form(request: Request) -> Response:
    return templates.TemplateResponse(
        request,
        'add_expense.html',
        {
            'expense_variant_enum': ExpenseVariant,
            'expense_source_enum': ExpenseSource,
        },
    )


@router.post('/add_expense')
def submit_add_expense_form(
    expense: Annotated[ExpenseCreate, Form()],
    db: DbSession,
) -> RedirectResponse:
    create_expense(db, expense)
    return RedirectResponse(url='/', status_code=303)


@router.get('/expense_delete/{expense_id}')
def delete_expense(
    expense_id: int,
    db: DbSession,
) -> RedirectResponse:
    success = delete_expense_by_id(db, expense_id)
    if not success:
        raise HTTPException(status_code=404, detail='Expense not found')
    return RedirectResponse(url='/expenses_view', status_code=303)


@router.get('/expense_edit/{expense_id}', response_class=HTMLResponse)
def open_edit_expense_form(
    expense_id: int,
    request: Request,
    db: DbSession,
) -> Response:
    expense = get_expense(db, expense_id)
    if expense is None:
        raise HTTPException(status_code=404, detail='Expense not found')
    return templates.TemplateResponse(
        request,
        'edit_expense.html',
        {
            'expense': expense,
            'expense_variant_enum': ExpenseVariant,
            'expense_source_enum': ExpenseSource,
        },
    )


@router.post('/expense_edit/{expense_id}')
def submit_edit_expense(
    expense_id: int,
    request: Request,
    edit_params: Annotated[ExpenseUpdate, Form()],
    db: DbSession,
) -> Response:
    try:
        edit_result = edit_expense(db, expense_id, edit_params)
    except ValueError as e:
        expense = get_expense(db, expense_id)
        if expense is None:
            raise HTTPException(status_code=404, detail='Expense not found') from None
        return templates.TemplateResponse(
            request,
            'edit_expense.html',
            {
                'expense': expense,
                'expense_variant_enum': ExpenseVariant,
                'expense_source_enum': ExpenseSource,
                'error_message': str(e),
            },
        )
    return RedirectResponse('/expenses_view', status_code=edit_result)


@router.get('/analytics', response_class=HTMLResponse)
def view_analytics(request: Request) -> Response:
    return templates.TemplateResponse(
        request,
        'analytics.html',
        {
            'period_enum': Period,
            'default_period': Period.YEAR,
            'default_columns': DEFAULT_ANALYTICS_COLUMNS,
            'max_columns': MAX_ANALYTICS_COLUMNS,
        },
    )


@router.get('/analytics_data')
def analytics_data(
    db: DbSession,
    period: Period = Period.YEAR,
    columns: Annotated[int, Query(ge=1, le=MAX_ANALYTICS_COLUMNS)] = DEFAULT_ANALYTICS_COLUMNS,
) -> AnalyticsData:
    totals = build_period_totals(
        get_monthly_purchases(db),
        get_monthly_sales(db),
        get_monthly_grading_fees(db),
        get_monthly_misc(db),
        period,
        columns,
        date.today(),  # noqa: DTZ011
    )
    return {
        'labels': [t.label for t in totals],
        'purchases': [t.purchases for t in totals],
        'sales': [t.sales for t in totals],
        'profit_on_sales': [t.profit_on_sales for t in totals],
        'profit_loss': [t.profit_loss for t in totals],
        'grading_fees': [t.grading_fees for t in totals],
        'profit_loss_after_fees': [t.profit_loss_after_fees for t in totals],
        'misc': [t.misc for t in totals],
    }


def era_names(era: Era | None) -> dict[str, str]:
    """The key is used in the names of the CSS colours (--era-...)"""
    if era is None:
        return {'key': 'none', 'label': 'None'}
    return {'key': era.name.lower(), 'label': era.value}


@router.get('/purchase_breakdowns', response_class=HTMLResponse)
def view_purchase_breakdowns(request: Request, db: DbSession) -> Response:
    breakdowns = build_purchase_breakdowns(get_purchase_groups(db))
    purchases = {
        'year': [{'label': str(year), **asdict(t)} for year, t in breakdowns.by_year.items()],
        'era': [{**era_names(era), **asdict(t)} for era, t in breakdowns.by_era.items()],
        'status': [
            {'label': format_enum(status), **asdict(t)}
            for status, t in breakdowns.by_status.items()
        ],
        'route': [
            {'label': format_enum(route), **asdict(t)} for route, t in breakdowns.by_route.items()
        ],
    }
    return templates.TemplateResponse(
        request,
        'purchase_breakdowns.html',
        {'purchases': purchases},
    )


@router.get('/yearly_purchases_by_era', response_class=HTMLResponse)
def view_yearly_purchases_by_era(request: Request, db: DbSession) -> Response:
    totals = build_yearly_era_amounts(get_purchase_groups(db))
    era_purchases = {
        'labels': [str(year) for year in totals.years],
        'eras': [
            {
                **era_names(era),
                'purchases': purchases,
            }
            for era, purchases in totals.by_era.items()
        ],
    }
    return templates.TemplateResponse(
        request,
        'yearly_purchases_by_era.html',
        {'era_purchases': era_purchases},
    )


@router.get('/profit_breakdowns', response_class=HTMLResponse)
def view_profit_breakdowns(request: Request, db: DbSession) -> Response:
    era_profits = [
        {
            **era_names(p.era),
            'percent': p.percent,
            'net_jpy': p.net_jpy,
            'total_cost': p.total_cost,
            'num_sold': p.num_sold,
        }
        for p in build_era_profits(get_profits_by_set(db))
    ]
    return templates.TemplateResponse(
        request,
        'profit_breakdowns.html',
        {'era_profits': era_profits},
    )


def slice_items(
    items: Sequence[Item],
    skip: int,
    show_limit: int,
) -> Sequence[Item]:
    return items[skip : skip + show_limit]


def generate_page_urls(
    request: Request,
    skip: int,
    show_limit: int,
    num_results: int,
) -> tuple[str, str]:
    if skip > 0:
        prev_url = str(request.url.include_query_params(skip=max(0, skip - show_limit)))
    else:
        prev_url = 'none'

    if skip + show_limit < num_results:
        next_url = str(request.url.include_query_params(skip=skip + show_limit))
    else:
        next_url = 'none'
    return prev_url, next_url


def format_dollar(value: float | None) -> str:
    if value is None:
        return ''
    return f'${value:,.2f}'


def format_yen(value: float | None) -> str:
    if value is None:
        return ''
    return f'¥{value:,.0f}'


def format_sale_amount(value: float | None, currency: SaleCurrency) -> str:
    if currency == SaleCurrency.JPY:
        return format_yen(value)
    return format_dollar(value)


def format_yen_with_decimal(value: float | None) -> str:
    if value is None:
        return ''
    return f'¥{value:,.2f}'


def format_percent(value: float | None) -> str:
    if value is None:
        return ''
    return f'{value:,.1f}%'


def format_net_percent(value: float | None) -> str:
    if value is None:
        return ''
    # Clamped so extreme outliers (e.g. a ¥1 purchase) can't widen the column; + 0.0 avoids '-0.0%'
    clamped = min(max(round(value, 1), -999.9), 9999.9) + 0.0
    return f'{clamped:.1f}%'


LANGUAGE_FLAGS = {
    Language.JAPANESE: '🇯🇵',
    Language.ENGLISH: '🇬🇧',
    Language.FRENCH: '🇫🇷',
    Language.GERMAN: '🇩🇪',
    Language.SPANISH: '🇪🇸',
    Language.ITALIAN: '🇮🇹',
    Language.DUTCH: '🇳🇱',
    Language.PORTUGUESE: '🇵🇹',
    Language.POLISH: '🇵🇱',
    Language.RUSSIAN: '🇷🇺',
    Language.LATIN_AMERICAN: '🇲🇽',
    Language.CHINESE_SIMPLIFIED: '🇨🇳',
    Language.CHINESE_TRADITIONAL: '🇹🇼',
    Language.KOREAN: '🇰🇷',
    Language.THAI: '🇹🇭',
    Language.INDONESIAN: '🇮🇩',
}


def format_language_flag(language: Language | None) -> str:
    if language is None:
        return ''
    return LANGUAGE_FLAGS[language]


def format_enum(e: E) -> str:
    return e.name.title().replace('_', ' ') if e else ''


def format_grading_company_enum(e: GradingCompany) -> str:
    return e.name if e else ''


def format_selling_platform_enum(e: SellingPlatform | None) -> str:
    if e is None:
        return ''
    special_words = {'EBAY': 'eBay', 'USD': 'USD', 'JPY': 'JPY'}
    return ' '.join(special_words.get(w, w.title()) for w in e.name.split('_'))


templates.env.filters['dollar'] = format_dollar
templates.env.filters['yen'] = format_yen
templates.env.filters['sale_amount'] = format_sale_amount
templates.env.filters['decimal_yen'] = format_yen_with_decimal
templates.env.filters['percent'] = format_percent
templates.env.filters['net_percent'] = format_net_percent
templates.env.filters['enum'] = format_enum
templates.env.filters['language_flag'] = format_language_flag
templates.env.filters['grading_company_enum_format'] = format_grading_company_enum
templates.env.filters['selling_platform_enum_format'] = format_selling_platform_enum
templates.env.filters['pokemon_sprite'] = find_pokemon
