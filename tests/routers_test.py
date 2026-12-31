import re
from collections.abc import Callable
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src import (
    crud,
    item_enums,
    routers,
    schemas,
)
from src.models import (
    Expense,
    Item,
    Refund,
    Remuneration,
)

from .conftest import (
    ExpenseFactory,
    ItemFactory,
    RefundFactory,
    RemunerationFactory,
    closed_item,
    column_values,
    form_field_names,
    purchase_grading,
    totals_row,
)


def test_read_root(client: TestClient) -> None:
    response = client.get('/')
    assert response.status_code == 200


def test_view_items_no_items(client: TestClient) -> None:
    response = client.get('/items_view')
    assert response.status_code == 200


def test_view_items_shows_seeded_item(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(name='SMOKE_TEST_ITEM')
    db_session.add(item)
    db_session.flush()

    response = client.get('/items_view')
    assert response.status_code == 200
    assert 'SMOKE_TEST_ITEM' in response.text


def test_view_items_shows_total_count_beyond_first_chunk(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routers, 'TABLE_CHUNK_SIZE', 1)
    db_session.add_all([item_factory.get(idx=i) for i in range(1, 4)])
    db_session.flush()

    response = client.get('/items_view')

    assert '3 items' in response.text


def test_view_items_shows_only_first_chunk(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routers, 'TABLE_CHUNK_SIZE', 2)
    db_session.add_all([item_factory.get(idx=i, name=f'ITEM_{i}') for i in range(1, 4)])
    db_session.flush()

    response = client.get('/items_view')

    assert 'ITEM_3' in response.text
    assert 'ITEM_2' in response.text
    assert 'ITEM_1' not in response.text


def test_view_items_sets_next_url_when_more_items(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routers, 'TABLE_CHUNK_SIZE', 2)
    db_session.add_all([item_factory.get(idx=i) for i in range(1, 4)])
    db_session.flush()

    response = client.get('/items_view')

    assert 'data-next-url="/items_rows?before_id=2"' in response.text


def test_view_items_next_url_keeps_search(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routers, 'TABLE_CHUNK_SIZE', 1)
    db_session.add_all([item_factory.get(idx=i, name='MATCH') for i in range(1, 3)])
    db_session.flush()

    response = client.get('/items_view', params={'name': 'MATCH'})

    assert 'data-next-url="/items_rows?name=MATCH&amp;before_id=2"' in response.text


def test_view_items_leaves_next_url_unset_when_all_items_shown(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routers, 'TABLE_CHUNK_SIZE', 2)
    db_session.add_all([item_factory.get(idx=i) for i in range(1, 3)])
    db_session.flush()

    response = client.get('/items_view')

    assert 'data-next-url' not in response.text


def test_items_rows_returns_next_chunk(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routers, 'TABLE_CHUNK_SIZE', 1)
    db_session.add_all([item_factory.get(idx=i, name=f'ITEM_{i}') for i in range(1, 4)])
    db_session.flush()

    response = client.get('/items_rows', params={'before_id': 3})

    assert 'ITEM_2' in response.text
    assert 'ITEM_1' not in response.text
    assert 'ITEM_3' not in response.text


def test_items_rows_sets_next_url_header_when_more_items(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routers, 'TABLE_CHUNK_SIZE', 1)
    db_session.add_all([item_factory.get(idx=i, name='MATCH') for i in range(1, 4)])
    db_session.flush()

    response = client.get('/items_rows', params={'name': 'MATCH', 'before_id': 3})

    assert response.headers['X-Next-Url'] == '/items_rows?name=MATCH&before_id=2'


def test_items_rows_leaves_next_url_header_unset_on_last_chunk(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routers, 'TABLE_CHUNK_SIZE', 2)
    db_session.add_all([item_factory.get(idx=i) for i in range(1, 4)])
    db_session.flush()

    response = client.get('/items_rows', params={'before_id': 3})

    assert 'X-Next-Url' not in response.headers


def test_items_rows_applies_search(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    db_session.add_all(
        [
            item_factory.get(idx=1, name='MATCH', set_name='SET_ONE'),
            item_factory.get(idx=2, name='OTHER', set_name='SET_TWO'),
            item_factory.get(idx=3, name='MATCH', set_name='SET_THREE'),
        ],
    )
    db_session.flush()

    response = client.get('/items_rows', params={'name': 'MATCH', 'before_id': 3})

    assert 'SET_ONE' in response.text
    assert 'SET_TWO' not in response.text


def test_items_rows_edit_link_return_query_leaves_out_before_id(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    db_session.add(item_factory.get(idx=1, name='MATCH'))
    db_session.flush()

    response = client.get('/items_rows', params={'name': 'MATCH', 'before_id': 2})

    assert '/edit/1?return_query=name%3DMATCH"' in response.text


def test_item_details_shows_item_details(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    db_session.add(item_factory.get(idx=1, details='DETAILS_TEXT'))
    db_session.flush()

    response = client.get('/item_details/1')

    assert response.status_code == 200
    assert 'DETAILS_TEXT' in response.text


def test_item_details_missing_item_returns_404(client: TestClient) -> None:
    response = client.get('/item_details/1')

    assert response.status_code == 404


def test_view_items_search_form_has_every_search_field(client: TestClient) -> None:
    response = client.get('/items_view')

    field_names = set(re.findall(r'<(?:input|select)[^>]*name="(\w+)"', response.text))
    assert field_names == set(schemas.ItemSearch.model_fields)


def test_view_items_shows_search_result_count(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    db_session.add_all(
        [
            item_factory.get(idx=1, name='MATCH'),
            item_factory.get(idx=2, name='MATCH'),
            item_factory.get(idx=3, name='OTHER'),
        ],
    )
    db_session.flush()

    response = client.get('/items_view', params={'name': 'MATCH'})

    assert '2 items' in response.text


def test_view_items_no_qualifiers_shows_item_without_qualifiers(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    plain = item_factory.get(idx=1, name='PLAIN_ITEM', qualifiers=[])
    qualified = item_factory.get(
        idx=2,
        name='QUALIFIED_ITEM',
        qualifiers=[item_enums.Qualifier.FIRST_EDITION],
    )
    db_session.add_all([plain, qualified])
    db_session.flush()

    response = client.get('/items_view', params={'no_qualifiers': 'true'})

    assert 'PLAIN_ITEM' in response.text


def test_view_items_no_qualifiers_hides_item_with_qualifiers(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    plain = item_factory.get(idx=1, name='PLAIN_ITEM', qualifiers=[])
    qualified = item_factory.get(
        idx=2,
        name='QUALIFIED_ITEM',
        qualifiers=[item_enums.Qualifier.FIRST_EDITION],
    )
    db_session.add_all([plain, qualified])
    db_session.flush()

    response = client.get('/items_view', params={'no_qualifiers': 'true'})

    assert 'QUALIFIED_ITEM' not in response.text


def test_view_items_no_qualifiers_checkbox_stays_checked(client: TestClient) -> None:
    response = client.get('/items_view', params={'no_qualifiers': 'true'})

    assert 'value="true" checked' in response.text


def test_submit_edit_item(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(name='BEFORE_EDIT')
    db_session.add(item)
    db_session.flush()

    response = client.post(
        f'/edit/{item.id}',
        data={'name': 'AFTER_EDIT'},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers['location'] == '/items_view'
    assert item.name == 'AFTER_EDIT'


def test_edit_item_form_field_names_match_schema(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get()
    db_session.add(item)
    db_session.flush()

    response = client.get(f'/edit/{item.id}')
    assert form_field_names(response.text) <= set(schemas.ItemUpdate.model_fields)


def test_submit_edit_item_purchase_grading_fields(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(purchase_grading_company=item_enums.GradingCompany.RAW)
    db_session.add(item)
    db_session.flush()

    response = client.post(
        f'/edit/{item.id}',
        data={
            'purchase_grading_company': 'PSA',
            'purchase_grade': '9',
            'purchase_cert': '12345',
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert item.purchase_grading_company == item_enums.GradingCompany.PSA
    assert item.purchase_grade == 9.0
    assert item.purchase_cert == 12345


def test_submit_edit_item_group_discount_on_sold_item(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = closed_item(item_factory)
    db_session.add(item)
    db_session.flush()

    response = client.post(
        f'/edit/{item.id}',
        data={'group_discount': 'on'},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert item.group_discount is True


def test_submit_edit_item_group_discount_on_unsold_item_shows_error(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(status=item_enums.Status.STORAGE)
    db_session.add(item)
    db_session.flush()

    response = client.post(
        f'/edit/{item.id}',
        data={'group_discount': 'on'},
        follow_redirects=False,
    )
    assert response.status_code == 200
    assert 'Group discount cannot be assigned to an unsold item' in response.text
    assert item.group_discount is False


def test_submit_edit_item_list_type_on_listed_item(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(
        status=item_enums.Status.LISTED,
        intent=item_enums.Intent.SELL,
        list_type=item_enums.ListingType.FIXED,
        list_price=2000.0,
        list_date=date(2026, 1, 1),
        selling_platform=item_enums.SellingPlatform.EBAY,
    )
    db_session.add(item)
    db_session.flush()

    response = client.post(
        f'/edit/{item.id}',
        data={'list_type': 'AUCTION'},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert item.list_type == item_enums.ListingType.AUCTION


def test_submit_add_item_form(
    client: TestClient,
    db_session: Session,
) -> None:
    response = client.post(
        '/add_item',
        data={
            'name': 'FORM_CREATED',
            'set_name': 'Jungle',
            'category': 'CARD',
            'language': 'KOREAN',
            'qualifiers': ['UNLIMITED', 'CRYSTAL'],
            'details': '',
            'purchase_date': '2025-05-05',
            'purchase_price': '1000',
            'status': 'STORAGE',
            'intent': 'SELL',
            'import_fee': '0',
            'purchase_grading_company': 'RAW',
            'purchase_grade': '',
            'purchase_cert': '',
            'list_price': '',
            'list_type': 'NO_LIST',
            'list_date': '',
            'sale_total': '',
            'sale_date': '',
            'shipping': '',
            'sale_fee': '',
            'jpy_exchange_rate': '',
            'object_variant': 'STANDARD',
            'audit_target': 'on',
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers['location'] == '/items_view'

    item = db_session.query(Item).filter(Item.name == 'FORM_CREATED').one()
    assert item.language == item_enums.Language.KOREAN
    assert item.qualifiers == [item_enums.Qualifier.UNLIMITED, item_enums.Qualifier.CRYSTAL]
    assert item.audit_target is True
    assert item.group_discount is False


def test_view_items_search_with_pagination_params(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    items = [
        item_factory.get(idx=1, name='FINDME', language=item_enums.Language.KOREAN),
        item_factory.get(idx=2, name='HIDDEN', language=item_enums.Language.GERMAN),
    ]
    db_session.add_all(items)
    db_session.flush()

    response = client.get(
        '/items_view',
        params={
            'language': 'KOREAN',
            'name': '',
            'skip': 0,
            'show_limit': 100,
        },
    )
    assert response.status_code == 200
    assert 'FINDME' in response.text
    assert 'HIDDEN' not in response.text


def test_submit_edit_grading_record(
    client: TestClient,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory(
        grading_fees=[10],
        grades=[9.0],
        certs=[111],
        is_cracked_flags=[False],
    )
    record = item.submissions[0]

    form_page = client.get(f'/grading_record_edit/{record.id}')
    assert form_page.status_code == 200

    response = client.post(
        f'/grading_record_edit/{record.id}',
        data={'grading_fee': '25', 'grade': '9.5', 'cert': '222', 'is_cracked': 'on'},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert record.grading_fee == 25
    assert record.grade == 9.5
    assert record.cert == 222
    assert record.is_cracked is True


def test_submit_edit_grading_record_partial_required_fields_shows_error(
    client: TestClient,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory()
    record = item.submissions[0]
    assert record.grading_fee is None
    assert record.grade is None
    assert record.cert is None

    response = client.post(
        f'/grading_record_edit/{record.id}',
        data={'grading_fee': '', 'grade': '9.5', 'cert': ''},
        follow_redirects=False,
    )
    assert response.status_code == 200
    assert (
        'A grading record requires grading fee, grade, and cert to all be set, or all be none'
        in response.text
    )
    assert record.grade is None


def test_submit_edit_grading_record_partial_removal_shows_error(
    client: TestClient,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory(
        grading_fees=[10],
        grades=[9.0],
        certs=[111],
        intent=item_enums.Intent.GRADE,
    )
    record = item.submissions[0]

    response = client.post(
        f'/grading_record_edit/{record.id}',
        data={'grading_fee': '10', 'grade': '9.0', 'cert': ''},
        follow_redirects=False,
    )
    assert response.status_code == 200
    assert (
        'A grading record requires grading fee, grade, and cert to all be set, or all be none'
        in response.text
    )
    assert record.cert == 111


def test_submit_edit_grading_record_removing_grading_info_sets_item_status_to_submitted(
    client: TestClient,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory(
        grading_fees=[10],
        grades=[9.0],
        certs=[111],
        intent=item_enums.Intent.GRADE,
        status=item_enums.Status.STORAGE,
    )
    record = item.submissions[0]

    response = client.post(
        f'/grading_record_edit/{record.id}',
        data={'grading_fee': '', 'grade': '', 'cert': ''},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert record.grading_fee is None
    assert record.grade is None
    assert record.cert is None
    assert item.status == item_enums.Status.SUBMITTED


def test_add_submission_duplicate_sub_number_shows_error(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    first_item = item_factory.get(idx=1, intent=item_enums.Intent.GRADE)
    second_item = item_factory.get(idx=2, intent=item_enums.Intent.GRADE)
    db_session.add_all([first_item, second_item])
    db_session.flush()

    first = client.post(
        '/add_submission',
        data={
            'submission_number': '5',
            'submission_company': 'PSA',
            'submission_date': '2025-06-01',
            'item_ids': [str(first_item.id)],
        },
        follow_redirects=False,
    )
    assert first.status_code == 303

    duplicate = client.post(
        '/add_submission',
        data={
            'submission_number': '5',
            'submission_company': 'PSA',
            'submission_date': '2025-06-01',
            'item_ids': [str(second_item.id)],
        },
        follow_redirects=False,
    )
    assert duplicate.status_code == 200
    assert 'Submission number 5 is not valid' in duplicate.text


def test_add_submission_duplicate_item_ids_shows_error(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(idx=1, intent=item_enums.Intent.GRADE)
    db_session.add(item)
    db_session.flush()

    response = client.post(
        '/add_submission',
        data={
            'submission_number': '5',
            'submission_company': 'PSA',
            'submission_date': '2025-06-01',
            'item_ids': [str(item.id), str(item.id)],
        },
        follow_redirects=False,
    )
    assert response.status_code == 200
    assert 'Cannot add the same item to a submission more than once' in response.text
    assert crud.get_total_number_of_submissions(db_session) == 0


def test_add_submission_negative_sub_number_shows_error(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(idx=1, intent=item_enums.Intent.GRADE)
    db_session.add(item)
    db_session.flush()

    submission = client.post(
        '/add_submission',
        data={
            'submission_number': '-1',
            'submission_company': 'PSA',
            'submission_date': '2025-06-01',
            'item_ids': [str(item.id)],
        },
        follow_redirects=False,
    )
    assert submission.status_code == 200


def test_submit_edit_grading_record_unchecked_checkbox_clears_is_cracked(
    client: TestClient,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory(
        grading_fees=[10],
        grades=[9.0],
        certs=[111],
        is_cracked_flags=[True],
        intent=item_enums.Intent.GRADE,
    )
    record = item.submissions[0]

    # Browsers omit unchecked checkboxes from the form body entirely
    response = client.post(
        f'/grading_record_edit/{record.id}',
        data={'grading_fee': '', 'grade': '', 'cert': ''},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert record.is_cracked is False


def test_submit_edit_item_closed_to_non_closed_without_removing_sale_info_shows_error(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = closed_item(item_factory)
    db_session.add(item)
    db_session.flush()

    response = client.post(
        f'/edit/{item.id}',
        data={'status': 'STORAGE'},
        follow_redirects=False,
    )
    assert response.status_code == 200
    assert 'requires the following fields to be null' in response.text
    db_session.refresh(item)
    assert item.status == item_enums.Status.CLOSED


def test_submit_edit_item_closed_to_non_closed_with_removing_sale_info(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = closed_item(item_factory)
    db_session.add(item)
    db_session.flush()

    response = client.post(
        f'/edit/{item.id}',
        data={
            'status': 'STORAGE',
            'sale_total': '',
            'sale_date': '',
            'shipping': '',
            'sale_fee': '',
            'jpy_exchange_rate': '',
            'list_price': '',
            'list_date': '',
            'list_type': 'NO_LIST',
            'selling_platform': '',
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    db_session.refresh(item)
    assert item.status == item_enums.Status.STORAGE
    assert item.sale_total is None
    assert item.sale_date is None
    assert item.list_price is None
    assert item.selling_platform is None


def test_submit_edit_item_closed_to_listed_keeps_existing_list_fields(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = closed_item(item_factory)
    db_session.add(item)
    db_session.flush()

    response = client.post(
        f'/edit/{item.id}',
        data={
            'status': 'LISTED',
            'sale_total': '',
            'sale_date': '',
            'shipping': '',
            'sale_fee': '',
            'jpy_exchange_rate': '',
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    db_session.refresh(item)
    assert item.status == item_enums.Status.LISTED
    assert item.list_price == 2000.0
    assert item.sale_total is None


def test_submit_edit_item_invalid_intent_status_pair_shows_error(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = closed_item(item_factory)
    db_session.add(item)
    db_session.flush()

    response = client.post(
        f'/edit/{item.id}',
        data={'status': 'SUBMITTED'},
        follow_redirects=False,
    )
    assert response.status_code == 200
    assert 'Cannot update item with intent of SELL to have status of SUBMITTED' in response.text
    db_session.refresh(item)
    assert item.status == item_enums.Status.CLOSED


def test_submit_edit_item_removing_required_field_shows_error(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(idx=1, name='KEEP_ME')
    db_session.add(item)
    db_session.flush()

    response = client.post(
        f'/edit/{item.id}',
        data={'name': '', 'details': 'edited'},
        follow_redirects=False,
    )
    assert response.status_code == 200
    assert 'The following fields cannot be removed:' in response.text
    assert 'name' in response.text
    db_session.refresh(item)
    assert item.name == 'KEEP_ME'
    assert item.details is None


def test_submit_edit_item_to_submitted_shows_error(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(idx=1, intent=item_enums.Intent.GRADE)
    db_session.add(item)
    db_session.flush()

    response = client.post(
        f'/edit/{item.id}',
        data={'status': 'SUBMITTED'},
        follow_redirects=False,
    )
    assert response.status_code == 200
    assert 'An item can only be set to SUBMITTED by adding it to a submission' in response.text
    db_session.refresh(item)
    assert item.status == item_enums.Status.STORAGE


ADD_REFUND_FORM_DATA = {
    'item_id': '',
    'refund_amount_usd': '12.50',
    'refund_date': '2025-06-01',
    'refund_reason': 'DAMAGE',
    'usd_to_jpy_rate': '150',
}


def test_show_add_refund_form(client: TestClient) -> None:
    response = client.get('/add_refund')
    assert response.status_code == 200
    assert '<h1 class="sr-only">Add refund</h1>' in response.text


def test_submit_add_refund_form_redirects_to_root(client: TestClient) -> None:
    response = client.post('/add_refund', data=ADD_REFUND_FORM_DATA, follow_redirects=False)
    assert (response.status_code, response.headers['location']) == (303, '/')


def test_submit_add_refund_form_stores_given_values(
    client: TestClient,
    db_session: Session,
) -> None:
    client.post('/add_refund', data=ADD_REFUND_FORM_DATA, follow_redirects=False)

    refund = db_session.query(Refund).one()
    assert column_values(refund) == {
        'item_id': None,
        'refund_amount_usd': 12.50,
        'refund_date': date(2025, 6, 1),
        'refund_reason': item_enums.RefundReason.DAMAGE,
        'usd_to_jpy_rate': 150.0,
    }


def test_submit_add_refund_form_linked_to_item_sets_item_id(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get()
    db_session.add(item)
    db_session.flush()

    client.post(
        '/add_refund',
        data={**ADD_REFUND_FORM_DATA, 'item_id': str(item.id)},
        follow_redirects=False,
    )
    assert db_session.query(Refund).one().item_id == item.id


def test_submit_add_refund_form_missing_required_field_returns_422(client: TestClient) -> None:
    response = client.post(
        '/add_refund',
        data={**ADD_REFUND_FORM_DATA, 'refund_amount_usd': ''},
        follow_redirects=False,
    )
    assert response.status_code == 422


def test_submit_add_refund_form_missing_required_field_adds_no_row(
    client: TestClient,
    db_session: Session,
) -> None:
    client.post(
        '/add_refund',
        data={**ADD_REFUND_FORM_DATA, 'refund_amount_usd': ''},
        follow_redirects=False,
    )
    assert db_session.query(Refund).count() == 0


def test_view_refunds_no_refunds(client: TestClient) -> None:
    response = client.get('/refunds_view')
    assert 'No refunds found.' in response.text


def test_view_refunds_shows_item_name(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
    refund_factory: RefundFactory,
) -> None:
    item = item_factory.get(name='REFUNDED_ITEM')
    db_session.add(item)
    db_session.flush()
    db_session.add(refund_factory.get(item_id=item.id))
    db_session.flush()

    response = client.get('/refunds_view')
    assert 'REFUNDED_ITEM' in response.text


def test_view_refunds_shows_formatted_refund_amount_usd(
    client: TestClient,
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    db_session.add(refund_factory.get(refund_amount_usd=12.5))
    db_session.flush()

    response = client.get('/refunds_view')
    assert '$12.50' in response.text


def test_view_refunds_shows_formatted_refund_reason(
    client: TestClient,
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    db_session.add(refund_factory.get(refund_reason=item_enums.RefundReason.DAMAGE))
    db_session.flush()

    response = client.get('/refunds_view')
    assert 'Damage' in response.text


def test_view_refunds_with_refund_hides_empty_message(
    client: TestClient,
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    db_session.add(refund_factory.get())
    db_session.flush()

    response = client.get('/refunds_view')
    assert 'No refunds found.' not in response.text


def test_add_refund_form_field_names_match_schema(client: TestClient) -> None:
    response = client.get('/add_refund')
    assert form_field_names(response.text) == set(schemas.RefundCreate.model_fields)


def test_view_refunds_shows_formatted_refund_amount_jpy(
    client: TestClient,
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    db_session.add(refund_factory.get(refund_amount_usd=100.0, usd_to_jpy_rate=150.0))
    db_session.flush()

    response = client.get('/refunds_view')
    assert '¥15,000' in response.text


def test_delete_refund_redirects_to_refunds_view(
    client: TestClient,
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get()
    db_session.add(refund)
    db_session.flush()

    response = client.get(f'/refund_delete/{refund.id}', follow_redirects=False)
    assert (response.status_code, response.headers['location']) == (303, '/refunds_view')


def test_delete_refund_removes_refund(
    client: TestClient,
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get()
    db_session.add(refund)
    db_session.flush()

    client.get(f'/refund_delete/{refund.id}', follow_redirects=False)
    assert db_session.query(Refund).count() == 0


def test_delete_refund_not_found(client: TestClient) -> None:
    response = client.get('/refund_delete/100', follow_redirects=False)
    assert response.status_code == 404


def test_open_edit_refund_form_shows_current_refund_date(
    client: TestClient,
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get(refund_date=date(2026, 5, 5))
    db_session.add(refund)
    db_session.flush()

    response = client.get(f'/refund_edit/{refund.id}')
    assert 'value="2026-05-05"' in response.text


def test_open_edit_refund_form_not_found(client: TestClient) -> None:
    response = client.get('/refund_edit/100')
    assert response.status_code == 404


def test_edit_refund_form_field_names_match_schema(
    client: TestClient,
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get()
    db_session.add(refund)
    db_session.flush()

    response = client.get(f'/refund_edit/{refund.id}')
    assert form_field_names(response.text) == set(schemas.RefundUpdate.model_fields)


def test_submit_edit_refund_redirects_to_refunds_view(
    client: TestClient,
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get()
    db_session.add(refund)
    db_session.flush()

    response = client.post(
        f'/refund_edit/{refund.id}',
        data={'refund_amount_usd': '250'},
        follow_redirects=False,
    )
    assert (response.status_code, response.headers['location']) == (303, '/refunds_view')


def test_submit_edit_refund_changes_refund_amount_usd(
    client: TestClient,
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get()
    db_session.add(refund)
    db_session.flush()

    client.post(
        f'/refund_edit/{refund.id}',
        data={'refund_amount_usd': '250'},
        follow_redirects=False,
    )
    assert refund.refund_amount_usd == 250.0


def test_submit_edit_refund_changes_refund_reason(
    client: TestClient,
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get()
    db_session.add(refund)
    db_session.flush()

    client.post(
        f'/refund_edit/{refund.id}',
        data={'refund_reason': 'DAMAGE'},
        follow_redirects=False,
    )
    assert refund.refund_reason == item_enums.RefundReason.DAMAGE


def test_submit_edit_refund_changes_item_id_to_none(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
    refund_factory: RefundFactory,
) -> None:
    item = item_factory.get()
    db_session.add(item)
    db_session.flush()
    refund = refund_factory.get(item_id=item.id)
    db_session.add(refund)
    db_session.flush()

    client.post(
        f'/refund_edit/{refund.id}',
        data={'item_id': ''},
        follow_redirects=False,
    )
    assert refund.item_id is None


def test_submit_edit_refund_cleared_required_field_shows_error(
    client: TestClient,
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get()
    db_session.add(refund)
    db_session.flush()

    response = client.post(
        f'/refund_edit/{refund.id}',
        data={'refund_amount_usd': ''},
        follow_redirects=False,
    )
    assert 'cannot be removed' in response.text


def test_submit_edit_refund_cleared_required_field_leaves_refund_amount_usd(
    client: TestClient,
    db_session: Session,
    refund_factory: RefundFactory,
) -> None:
    refund = refund_factory.get(refund_amount_usd=175.0)
    db_session.add(refund)
    db_session.flush()

    client.post(
        f'/refund_edit/{refund.id}',
        data={'refund_amount_usd': ''},
        follow_redirects=False,
    )
    assert refund.refund_amount_usd == 175.0


ADD_REMUNERATION_FORM_DATA = {
    'item_id': '',
    'remuneration_amount_jpy': '15000',
    'remuneration_date': '2025-06-01',
    'remuneration_source': 'JAPAN_POST',
}


def test_show_add_remuneration_form(client: TestClient) -> None:
    response = client.get('/add_remuneration')
    assert response.status_code == 200
    assert '<h1 class="sr-only">Add remuneration</h1>' in response.text


def test_add_remuneration_form_field_names_match_schema(client: TestClient) -> None:
    response = client.get('/add_remuneration')
    assert form_field_names(response.text) == set(schemas.RemunerationCreate.model_fields)


def test_submit_add_remuneration_form_redirects_to_root(client: TestClient) -> None:
    response = client.post(
        '/add_remuneration',
        data=ADD_REMUNERATION_FORM_DATA,
        follow_redirects=False,
    )
    assert (response.status_code, response.headers['location']) == (303, '/')


def test_submit_add_remuneration_form_stores_given_values(
    client: TestClient,
    db_session: Session,
) -> None:
    client.post('/add_remuneration', data=ADD_REMUNERATION_FORM_DATA, follow_redirects=False)

    remuneration = db_session.query(Remuneration).one()
    assert column_values(remuneration) == {
        'item_id': None,
        'remuneration_amount_jpy': 15000,
        'remuneration_date': date(2025, 6, 1),
        'remuneration_source': item_enums.RemunerationSource.JAPAN_POST,
    }


def test_submit_add_remuneration_form_linked_to_item_sets_item_id(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get()
    db_session.add(item)
    db_session.flush()

    client.post(
        '/add_remuneration',
        data={**ADD_REMUNERATION_FORM_DATA, 'item_id': str(item.id)},
        follow_redirects=False,
    )
    assert db_session.query(Remuneration).one().item_id == item.id


def test_submit_add_remuneration_form_missing_required_field_returns_422(
    client: TestClient,
) -> None:
    response = client.post(
        '/add_remuneration',
        data={**ADD_REMUNERATION_FORM_DATA, 'remuneration_amount_jpy': ''},
        follow_redirects=False,
    )
    assert response.status_code == 422


def test_submit_add_remuneration_form_missing_required_field_adds_no_row(
    client: TestClient,
    db_session: Session,
) -> None:
    client.post(
        '/add_remuneration',
        data={**ADD_REMUNERATION_FORM_DATA, 'remuneration_amount_jpy': ''},
        follow_redirects=False,
    )
    assert db_session.query(Remuneration).count() == 0


def test_view_remunerations_no_remunerations(client: TestClient) -> None:
    response = client.get('/remunerations_view')
    assert 'No remunerations found.' in response.text


def test_view_remunerations_shows_item_name(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
    remuneration_factory: RemunerationFactory,
) -> None:
    item = item_factory.get(name='REMUNERATED_ITEM')
    db_session.add(item)
    db_session.flush()
    db_session.add(remuneration_factory.get(item_id=item.id))
    db_session.flush()

    response = client.get('/remunerations_view')
    assert 'REMUNERATED_ITEM' in response.text


def test_view_remunerations_shows_formatted_remuneration_amount_jpy(
    client: TestClient,
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    db_session.add(remuneration_factory.get(remuneration_amount_jpy=15000))
    db_session.flush()

    response = client.get('/remunerations_view')
    assert '¥15,000' in response.text


def test_view_remunerations_shows_formatted_remuneration_source(
    client: TestClient,
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    db_session.add(
        remuneration_factory.get(remuneration_source=item_enums.RemunerationSource.JAPAN_POST),
    )
    db_session.flush()

    response = client.get('/remunerations_view')
    assert 'Japan Post' in response.text


def test_view_remunerations_with_remuneration_hides_empty_message(
    client: TestClient,
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    db_session.add(remuneration_factory.get())
    db_session.flush()

    response = client.get('/remunerations_view')
    assert 'No remunerations found.' not in response.text


def test_delete_remuneration_redirects_to_remunerations_view(
    client: TestClient,
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get()
    db_session.add(remuneration)
    db_session.flush()

    response = client.get(f'/remuneration_delete/{remuneration.id}', follow_redirects=False)
    assert (response.status_code, response.headers['location']) == (303, '/remunerations_view')


def test_delete_remuneration_removes_remuneration(
    client: TestClient,
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get()
    db_session.add(remuneration)
    db_session.flush()

    client.get(f'/remuneration_delete/{remuneration.id}', follow_redirects=False)
    assert db_session.query(Remuneration).count() == 0


def test_delete_remuneration_not_found(client: TestClient) -> None:
    response = client.get('/remuneration_delete/100', follow_redirects=False)
    assert response.status_code == 404


def test_open_edit_remuneration_form_shows_current_remuneration_date(
    client: TestClient,
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get(remuneration_date=date(2026, 5, 5))
    db_session.add(remuneration)
    db_session.flush()

    response = client.get(f'/remuneration_edit/{remuneration.id}')
    assert 'value="2026-05-05"' in response.text


def test_open_edit_remuneration_form_not_found(client: TestClient) -> None:
    response = client.get('/remuneration_edit/100')
    assert response.status_code == 404


def test_edit_remuneration_form_field_names_match_schema(
    client: TestClient,
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get()
    db_session.add(remuneration)
    db_session.flush()

    response = client.get(f'/remuneration_edit/{remuneration.id}')
    assert form_field_names(response.text) == set(schemas.RemunerationUpdate.model_fields)


def test_submit_edit_remuneration_redirects_to_remunerations_view(
    client: TestClient,
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get()
    db_session.add(remuneration)
    db_session.flush()

    response = client.post(
        f'/remuneration_edit/{remuneration.id}',
        data={'remuneration_amount_jpy': '25000'},
        follow_redirects=False,
    )
    assert (response.status_code, response.headers['location']) == (303, '/remunerations_view')


def test_submit_edit_remuneration_changes_remuneration_amount_jpy(
    client: TestClient,
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get()
    db_session.add(remuneration)
    db_session.flush()

    client.post(
        f'/remuneration_edit/{remuneration.id}',
        data={'remuneration_amount_jpy': '25000'},
        follow_redirects=False,
    )
    assert remuneration.remuneration_amount_jpy == 25000


def test_submit_edit_remuneration_changes_remuneration_source(
    client: TestClient,
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get()
    db_session.add(remuneration)
    db_session.flush()

    client.post(
        f'/remuneration_edit/{remuneration.id}',
        data={'remuneration_source': 'EBAY'},
        follow_redirects=False,
    )
    assert remuneration.remuneration_source == item_enums.RemunerationSource.EBAY


def test_submit_edit_remuneration_changes_item_id_to_none(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
    remuneration_factory: RemunerationFactory,
) -> None:
    item = item_factory.get()
    db_session.add(item)
    db_session.flush()
    remuneration = remuneration_factory.get(item_id=item.id)
    db_session.add(remuneration)
    db_session.flush()

    client.post(
        f'/remuneration_edit/{remuneration.id}',
        data={'item_id': ''},
        follow_redirects=False,
    )
    assert remuneration.item_id is None


def test_submit_edit_remuneration_cleared_required_field_shows_error(
    client: TestClient,
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get()
    db_session.add(remuneration)
    db_session.flush()

    response = client.post(
        f'/remuneration_edit/{remuneration.id}',
        data={'remuneration_amount_jpy': ''},
        follow_redirects=False,
    )
    assert 'cannot be removed' in response.text


def test_submit_edit_remuneration_cleared_required_field_leaves_remuneration_amount_jpy(
    client: TestClient,
    db_session: Session,
    remuneration_factory: RemunerationFactory,
) -> None:
    remuneration = remuneration_factory.get(remuneration_amount_jpy=18000)
    db_session.add(remuneration)
    db_session.flush()

    client.post(
        f'/remuneration_edit/{remuneration.id}',
        data={'remuneration_amount_jpy': ''},
        follow_redirects=False,
    )
    assert remuneration.remuneration_amount_jpy == 18000


ADD_EXPENSE_FORM_DATA = {
    'order_item': 'Toploaders',
    'order_type': 'PACKAGING',
    'volume': '2',
    'cost_jpy': '1200',
    'expense_date': '2025-06-01',
    'expense_location': 'AMAZON',
}


def test_show_add_expense_form(client: TestClient) -> None:
    response = client.get('/add_expense')
    assert response.status_code == 200
    assert '<h1 class="sr-only">Add expense</h1>' in response.text


def test_add_expense_form_field_names_match_schema(client: TestClient) -> None:
    response = client.get('/add_expense')
    assert form_field_names(response.text) == set(schemas.ExpenseCreate.model_fields)


def test_submit_add_expense_form_redirects_to_root(client: TestClient) -> None:
    response = client.post('/add_expense', data=ADD_EXPENSE_FORM_DATA, follow_redirects=False)
    assert (response.status_code, response.headers['location']) == (303, '/')


def test_submit_add_expense_form_stores_given_values(
    client: TestClient,
    db_session: Session,
) -> None:
    client.post('/add_expense', data=ADD_EXPENSE_FORM_DATA, follow_redirects=False)

    expense = db_session.query(Expense).one()
    assert column_values(expense) == {
        'order_item': 'Toploaders',
        'order_type': item_enums.ExpenseVariant.PACKAGING,
        'volume': 2,
        'cost_jpy': 1200,
        'expense_date': date(2025, 6, 1),
        'expense_location': item_enums.ExpenseSource.AMAZON,
    }


def test_submit_add_expense_form_missing_required_field_returns_422(client: TestClient) -> None:
    response = client.post(
        '/add_expense',
        data={**ADD_EXPENSE_FORM_DATA, 'cost_jpy': ''},
        follow_redirects=False,
    )
    assert response.status_code == 422


def test_submit_add_expense_form_missing_required_field_adds_no_row(
    client: TestClient,
    db_session: Session,
) -> None:
    client.post(
        '/add_expense',
        data={**ADD_EXPENSE_FORM_DATA, 'cost_jpy': ''},
        follow_redirects=False,
    )
    assert db_session.query(Expense).count() == 0


def test_view_expenses_no_expenses(client: TestClient) -> None:
    response = client.get('/expenses_view')
    assert 'No expenses found.' in response.text


def test_view_expenses_shows_order_item(
    client: TestClient,
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    db_session.add(expense_factory.get(order_item='SMOKE_TEST_EXPENSE'))
    db_session.flush()

    response = client.get('/expenses_view')
    assert 'SMOKE_TEST_EXPENSE' in response.text


def test_view_expenses_shows_formatted_order_type(
    client: TestClient,
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    db_session.add(expense_factory.get(order_type=item_enums.ExpenseVariant.POSTAGE_COST))
    db_session.flush()

    response = client.get('/expenses_view')
    assert 'Postage Cost' in response.text


def test_view_expenses_shows_formatted_expense_location(
    client: TestClient,
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    db_session.add(expense_factory.get(expense_location=item_enums.ExpenseSource.CARD_FANATIC))
    db_session.flush()

    response = client.get('/expenses_view')
    assert 'Card Fanatic' in response.text


def test_view_expenses_with_expense_hides_empty_message(
    client: TestClient,
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    db_session.add(expense_factory.get())
    db_session.flush()

    response = client.get('/expenses_view')
    assert 'No expenses found.' not in response.text


def test_delete_expense_redirects_to_expenses_view(
    client: TestClient,
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get()
    db_session.add(expense)
    db_session.flush()

    response = client.get(f'/expense_delete/{expense.id}', follow_redirects=False)
    assert (response.status_code, response.headers['location']) == (303, '/expenses_view')


def test_delete_expense_removes_expense(
    client: TestClient,
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get()
    db_session.add(expense)
    db_session.flush()

    client.get(f'/expense_delete/{expense.id}', follow_redirects=False)
    assert db_session.query(Expense).count() == 0


def test_delete_expense_not_found(client: TestClient) -> None:
    response = client.get('/expense_delete/100', follow_redirects=False)
    assert response.status_code == 404


def test_open_edit_expense_form_shows_current_order_item(
    client: TestClient,
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get(order_item='SMOKE_TEST_EXPENSE')
    db_session.add(expense)
    db_session.flush()

    response = client.get(f'/expense_edit/{expense.id}')
    assert 'value="SMOKE_TEST_EXPENSE"' in response.text


def test_open_edit_expense_form_not_found(client: TestClient) -> None:
    response = client.get('/expense_edit/100')
    assert response.status_code == 404


def test_edit_expense_form_field_names_match_schema(
    client: TestClient,
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get()
    db_session.add(expense)
    db_session.flush()

    response = client.get(f'/expense_edit/{expense.id}')
    assert form_field_names(response.text) == set(schemas.ExpenseUpdate.model_fields)


def test_submit_edit_expense_redirects_to_expenses_view(
    client: TestClient,
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get()
    db_session.add(expense)
    db_session.flush()

    response = client.post(
        f'/expense_edit/{expense.id}',
        data={'cost_jpy': '2500'},
        follow_redirects=False,
    )
    assert (response.status_code, response.headers['location']) == (303, '/expenses_view')


def test_submit_edit_expense_changes_cost_jpy(
    client: TestClient,
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get()
    db_session.add(expense)
    db_session.flush()

    client.post(
        f'/expense_edit/{expense.id}',
        data={'cost_jpy': '2500'},
        follow_redirects=False,
    )
    assert expense.cost_jpy == 2500


def test_submit_edit_expense_changes_expense_location(
    client: TestClient,
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get()
    db_session.add(expense)
    db_session.flush()

    client.post(
        f'/expense_edit/{expense.id}',
        data={'expense_location': 'RAKUTEN'},
        follow_redirects=False,
    )
    assert expense.expense_location == item_enums.ExpenseSource.RAKUTEN


def test_submit_edit_expense_cleared_required_field_shows_error(
    client: TestClient,
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get()
    db_session.add(expense)
    db_session.flush()

    response = client.post(
        f'/expense_edit/{expense.id}',
        data={'cost_jpy': ''},
        follow_redirects=False,
    )
    assert 'cannot be removed' in response.text


def test_submit_edit_expense_cleared_required_field_leaves_cost_jpy(
    client: TestClient,
    db_session: Session,
    expense_factory: ExpenseFactory,
) -> None:
    expense = expense_factory.get(cost_jpy=1800)
    db_session.add(expense)
    db_session.flush()

    client.post(
        f'/expense_edit/{expense.id}',
        data={'cost_jpy': ''},
        follow_redirects=False,
    )
    assert expense.cost_jpy == 1800


def test_delete_grading_record_resub_item_without_confirmation_returns_409(
    client: TestClient,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.RESUB,
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
    )
    response = client.get(
        f'/grading_record_delete/{item.submissions[0].id}',
        follow_redirects=False,
    )
    assert response.status_code == 409


def test_delete_grading_record_resub_item_with_confirmation_changes_intent(
    client: TestClient,
    db_session: Session,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.RESUB,
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
    )
    response = client.get(
        f'/grading_record_delete/{item.submissions[0].id}?confirm_resub_removal=true',
        follow_redirects=False,
    )
    assert response.status_code == 303
    db_session.refresh(item)
    assert item.intent == item_enums.Intent.TBD


def test_submit_edit_grading_record_set_cracked_on_resub_item_shows_error(
    client: TestClient,
    db_session: Session,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.RESUB,
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
    )
    record = item.submissions[0]
    response = client.post(
        f'/grading_record_edit/{record.id}',
        data={'is_cracked': 'on'},
        follow_redirects=False,
    )
    assert response.status_code == 200
    assert 'has an intent of RESUB, so removing its grade must be confirmed' in response.text
    db_session.refresh(record)
    assert record.is_cracked is False


def test_submit_edit_grading_record_set_cracked_on_resub_item_with_confirmation_changes_intent(
    client: TestClient,
    db_session: Session,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item = item_with_submissions_factory(
        intent=item_enums.Intent.RESUB,
        grading_fees=[1000],
        grades=[9.0],
        certs=[12345],
    )
    response = client.post(
        f'/grading_record_edit/{item.submissions[0].id}?confirm_resub_removal=true',
        data={'is_cracked': 'on'},
        follow_redirects=False,
    )
    assert response.status_code == 303
    db_session.refresh(item)
    assert item.intent == item_enums.Intent.TBD


def test_submit_edit_item_clear_resub_purchase_grade_shows_error(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(idx=1, intent=item_enums.Intent.RESUB, **purchase_grading(9.0))
    db_session.add(item)
    db_session.flush()

    response = client.post(
        f'/edit/{item.id}',
        data={'purchase_grading_company': 'RAW', 'purchase_grade': '', 'purchase_cert': ''},
        follow_redirects=False,
    )
    assert response.status_code == 200
    assert 'has an intent of RESUB, so removing its grade must be confirmed' in response.text
    db_session.refresh(item)
    assert item.purchase_grade == 9.0


def test_submit_edit_item_clear_resub_purchase_grade_with_confirmation_changes_intent(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(idx=1, intent=item_enums.Intent.RESUB, **purchase_grading(9.0))
    db_session.add(item)
    db_session.flush()

    response = client.post(
        f'/edit/{item.id}?confirm_resub_removal=true',
        data={'purchase_grading_company': 'RAW', 'purchase_grade': '', 'purchase_cert': ''},
        follow_redirects=False,
    )
    assert response.status_code == 303
    db_session.refresh(item)
    assert item.intent == item_enums.Intent.TBD


@pytest.mark.parametrize(
    ('grading_record_ids', 'submission_numbers', 'grades', 'is_cracked_flags'),
    [
        pytest.param([1], [1], [9.0], [False], id='no_previous_record'),
        pytest.param([1, 2], [1, 2], [8.0, 9.0], [True, False], id='previous_record_cracked'),
    ],
)
def test_view_grading_records_resub_delete_prompt_says_grade_removed(
    client: TestClient,
    item_with_submissions_factory: Callable[..., Item],
    grading_record_ids: list[int],
    submission_numbers: list[int],
    grades: list[float],
    is_cracked_flags: list[bool],
) -> None:
    item_with_submissions_factory(
        intent=item_enums.Intent.RESUB,
        grading_record_ids=grading_record_ids,
        submission_ids=grading_record_ids,
        submission_numbers=submission_numbers,
        grading_fees=[1000] * len(grades),
        grades=grades,
        certs=[11111 + i for i in range(len(grades))],
        is_cracked_flags=is_cracked_flags,
    )
    response = client.get('/grading_records_view')
    assert (
        'Deleting this grading record will remove its grade, and its intent will be changed '
        'to TBD.'
    ) in response.text


def test_view_grading_records_cracked_record_shows_no_card_cost_or_sale(
    client: TestClient,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item_with_submissions_factory(
        grading_record_ids=[1, 2],
        submission_ids=[1, 2],
        submission_numbers=[1, 2],
        grading_fees=[1000, 2000],
        is_cracked_flags=[True, False],
        purchase_price=7000,
        import_fee=0,
        sale_total=50.0,
        shipping=1.0,
        sale_fee=1.0,
        jpy_exchange_rate=100.0,
    )

    response = client.get('/grading_records_view')

    assert response.text.count('¥4,800') == 1
    assert response.text.count('¥7,000') == 1


@pytest.mark.usefixtures('records_across_submissions')
def test_view_grading_records_shows_total_count_beyond_first_chunk(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routers, 'TABLE_CHUNK_SIZE', 1)

    response = client.get('/grading_records_view')

    assert '5 records' in response.text


@pytest.mark.usefixtures('records_across_submissions')
def test_view_grading_records_shows_only_first_chunk(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routers, 'TABLE_CHUNK_SIZE', 2)

    response = client.get('/grading_records_view')

    assert 'ITEM_4' in response.text
    assert 'ITEM_3' in response.text
    assert 'ITEM_1' not in response.text


@pytest.mark.usefixtures('records_across_submissions')
def test_view_grading_records_sets_next_url_when_more_records(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routers, 'TABLE_CHUNK_SIZE', 2)

    response = client.get('/grading_records_view')

    assert 'data-next-url="/grading_records_rows?before_sub=2&amp;before_id=3"' in response.text


@pytest.mark.usefixtures('records_across_submissions')
def test_view_grading_records_leaves_next_url_unset_when_all_records_shown(
    client: TestClient,
) -> None:
    response = client.get('/grading_records_view')

    assert 'data-next-url' not in response.text


@pytest.mark.usefixtures('records_across_submissions')
def test_view_grading_records_marks_submission_end_at_chunk_boundary(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routers, 'TABLE_CHUNK_SIZE', 3)

    response = client.get('/grading_records_view')

    assert response.text.count('sub-end') == 2


@pytest.mark.usefixtures('records_across_submissions')
def test_grading_records_rows_returns_next_chunk(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routers, 'TABLE_CHUNK_SIZE', 2)

    response = client.get('/grading_records_rows', params={'before_sub': 2, 'before_id': 3})

    assert 'ITEM_1' in response.text
    assert 'ITEM_5' in response.text
    assert 'ITEM_2' not in response.text
    assert 'ITEM_3' not in response.text


@pytest.mark.usefixtures('records_across_submissions')
def test_grading_records_rows_sets_next_url_header_when_more_records(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routers, 'TABLE_CHUNK_SIZE', 2)

    response = client.get('/grading_records_rows', params={'before_sub': 2, 'before_id': 3})

    assert response.headers['X-Next-Url'] == '/grading_records_rows?before_sub=1&before_id=5'


@pytest.mark.usefixtures('records_across_submissions')
def test_grading_records_rows_leaves_next_url_header_unset_on_last_chunk(
    client: TestClient,
) -> None:
    response = client.get('/grading_records_rows', params={'before_sub': 2, 'before_id': 3})

    assert 'X-Next-Url' not in response.headers


@pytest.mark.usefixtures('records_across_submissions')
def test_grading_records_rows_leaves_last_record_unmarked_as_submission_end(
    client: TestClient,
) -> None:
    response = client.get('/grading_records_rows', params={'before_sub': 1, 'before_id': 5})

    assert 'sub-end' not in response.text


@pytest.mark.usefixtures('records_for_search')
def test_view_grading_records_shows_only_matching_records(client: TestClient) -> None:
    response = client.get('/grading_records_view', params={'name': 'golem', 'grade_min': '9'})

    assert '1 record<' in response.text
    assert 'Golem' in response.text
    assert 'Unown' not in response.text


@pytest.mark.usefixtures('records_for_search')
def test_view_grading_records_multiple_qualifiers_all_applied(client: TestClient) -> None:
    response = client.get(
        '/grading_records_view',
        params={'qualifiers': ['CRYSTAL', 'UNLIMITED']},
    )

    assert '0 records' in response.text


@pytest.mark.usefixtures('records_for_search')
def test_view_grading_records_next_url_keeps_search(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routers, 'TABLE_CHUNK_SIZE', 1)

    response = client.get('/grading_records_view', params={'name': 'Golem'})

    assert (
        'data-next-url="/grading_records_rows?name=Golem&amp;before_sub=20&amp;before_id=2"'
    ) in response.text


@pytest.mark.usefixtures('records_for_search')
def test_grading_records_rows_applies_search(client: TestClient) -> None:
    response = client.get(
        '/grading_records_rows',
        params={'name': 'Golem', 'before_sub': 31, 'before_id': 1},
    )

    assert 'Golem' in response.text
    assert 'Unown' not in response.text


@pytest.mark.usefixtures('records_for_search')
def test_view_grading_records_search_form_has_every_search_field(client: TestClient) -> None:
    response = client.get('/grading_records_view')

    field_names = set(re.findall(r'<(?:input|select)[^>]*name="(\w+)"', response.text))
    assert field_names == set(schemas.GradingRecordSearch.model_fields)


@pytest.mark.usefixtures('records_for_search')
def test_view_grading_records_shows_filter_chip(client: TestClient) -> None:
    response = client.get('/grading_records_view', params={'submission_company': 'CGC'})

    assert '<b>Company:</b> CGC' in response.text


@pytest.mark.usefixtures('records_for_search')
def test_view_grading_records_leaves_out_submitted_flag_from_links(client: TestClient) -> None:
    response = client.get('/grading_records_view', params={'submitted': '1'})

    assert 'class="filter-chip"' not in response.text
    assert '1 active' not in response.text
    assert 'href="/grading_record_edit/3"' in response.text


@pytest.mark.parametrize(
    'path',
    [
        pytest.param('/grading_records_view?name=Unown', id='view'),
        pytest.param('/grading_records_rows?name=Unown&before_sub=31&before_id=1', id='rows'),
    ],
)
@pytest.mark.usefixtures('records_for_search')
def test_grading_records_edit_and_delete_links_carry_search_query(
    client: TestClient,
    path: str,
) -> None:
    response = client.get(path)

    assert 'href="/grading_record_edit/3?return_query=name%3DUnown"' in response.text
    assert 'href="/grading_record_delete/3?return_query=name%3DUnown"' in response.text


def test_view_grading_records_resub_delete_link_carries_search_query(
    client: TestClient,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item_with_submissions_factory(
        name='Unown',
        intent=item_enums.Intent.RESUB,
        grading_fees=[1000],
        grades=[8.0],
        certs=[111],
    )

    response = client.get('/grading_records_view', params={'name': 'Unown'})

    assert (
        '/grading_record_delete/1?confirm_resub_removal=true&amp;return_query=name%3DUnown"'
    ) in response.text


@pytest.mark.usefixtures('records_for_search')
def test_open_edit_grading_record_form_links_back_to_search(client: TestClient) -> None:
    response = client.get('/grading_record_edit/3', params={'return_query': 'name=Unown'})

    assert 'action="/grading_record_edit/3?return_query=name%3DUnown"' in response.text
    assert 'href="/grading_records_view?name=Unown" class="btn btn-link">Cancel' in response.text


@pytest.mark.usefixtures('records_for_search')
def test_submit_edit_grading_record_redirects_to_search(client: TestClient) -> None:
    response = client.post(
        '/grading_record_edit/3',
        params={'return_query': 'name=Unown'},
        data={'grading_fee': '3000', 'grade': '9', 'cert': '333'},
        follow_redirects=False,
    )

    assert response.headers['location'] == '/grading_records_view?name=Unown'


@pytest.mark.usefixtures('records_for_search')
def test_delete_grading_record_redirects_to_search(client: TestClient) -> None:
    response = client.get(
        '/grading_record_delete/3',
        params={'return_query': 'name=Unown'},
        follow_redirects=False,
    )

    assert response.headers['location'] == '/grading_records_view?name=Unown'


def test_view_grading_records_shows_pokemon_sprite(
    client: TestClient,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item_with_submissions_factory(
        name="Blaine's Moltres",
        grading_record_ids=[1],
        submission_ids=[1],
        submission_numbers=[1],
    )

    response = client.get('/grading_records_view')

    assert '/static/img/sprites/moltres.png' in response.text


@pytest.mark.usefixtures('submissions_for_totals')
def test_view_submissions_summary_shows_totals_for_all_submissions(client: TestClient) -> None:
    response = client.get('/submissions_summary_view', params={'show_limit': 1})

    row = totals_row(response.text)
    for total in ('¥3,000', '¥4,800', '¥2,800'):
        assert total in row


def test_view_submissions_summary_shows_total_count_beyond_show_limit(
    client: TestClient,
    item_with_submissions_factory: Callable[..., Item],
) -> None:
    item_with_submissions_factory(
        grading_record_ids=[1, 2, 3],
        submission_ids=[1, 2, 3],
        submission_numbers=[1, 2, 3],
        is_cracked_flags=[True, True, False],
    )

    response = client.get('/submissions_summary_view', params={'show_limit': 1})

    assert '3 submissions' in response.text


def test_add_item_form_field_names_match_schema(client: TestClient) -> None:
    response = client.get('/add_item')
    assert form_field_names(response.text) <= set(schemas.ItemCreate.model_fields)


def test_submit_edit_item_sets_selling_platform(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(idx=1)
    db_session.add(item)
    db_session.flush()

    response = client.post(
        f'/edit/{item.id}',
        data={
            'status': 'LISTED',
            'list_price': '10',
            'list_type': 'FIXED',
            'list_date': '2026-01-01',
            'selling_platform': 'EBAY',
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    db_session.refresh(item)
    assert item.selling_platform == item_enums.SellingPlatform.EBAY


def test_view_items_search_by_selling_platform(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    listed_items = [
        item_factory.get(
            idx=i,
            name=name,
            status=item_enums.Status.LISTED,
            list_price=10.0,
            list_type=item_enums.ListingType.FIXED,
            list_date=date(2025, 6, 1),
            selling_platform=platform,
        )
        for i, (name, platform) in enumerate(
            [
                ('EBAY_ITEM', item_enums.SellingPlatform.EBAY),
                ('FANATICS_ITEM', item_enums.SellingPlatform.FANATICS),
            ],
            start=1,
        )
    ]
    unlisted = item_factory.get(idx=3, name='UNLISTED_ITEM')
    db_session.add_all([*listed_items, unlisted])
    db_session.flush()

    response = client.get('/items_view', params={'selling_platform': 'EBAY'})
    assert response.status_code == 200
    assert 'EBAY_ITEM' in response.text
    assert 'FANATICS_ITEM' not in response.text
    assert 'UNLISTED_ITEM' not in response.text


@pytest.mark.parametrize(
    ('platform', 'expected'),
    [
        pytest.param(item_enums.SellingPlatform.EBAY, 'eBay', id='ebay'),
        pytest.param(item_enums.SellingPlatform.FANATICS, 'Fanatics', id='single_word'),
        pytest.param(item_enums.SellingPlatform.OTHER_USD, 'Other USD', id='other_usd'),
        pytest.param(item_enums.SellingPlatform.OTHER_JPY, 'Other JPY', id='other_jpy'),
        pytest.param(None, '', id='none'),
    ],
)
def test_format_selling_platform_enum(
    platform: item_enums.SellingPlatform | None,
    expected: str,
) -> None:
    assert routers.format_selling_platform_enum(platform) == expected


def test_add_item_form_shows_formatted_selling_platforms(client: TestClient) -> None:
    response = client.get('/add_item')
    assert 'Other USD' in response.text
    assert 'Other JPY' in response.text


@pytest.mark.parametrize(
    ('value', 'currency', 'expected'),
    [
        pytest.param(5.49, item_enums.SaleCurrency.USD, '$5.49', id='usd'),
        pytest.param(5500.0, item_enums.SaleCurrency.JPY, '¥5,500', id='jpy'),
        pytest.param(None, item_enums.SaleCurrency.JPY, '', id='none'),
    ],
)
def test_format_sale_amount(
    value: float | None,
    currency: item_enums.SaleCurrency,
    expected: str,
) -> None:
    assert routers.format_sale_amount(value, currency) == expected


def test_view_items_shows_jpy_sale_in_yen(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(
        status=item_enums.Status.CLOSED,
        list_type=item_enums.ListingType.FIXED,
        list_date=date(2026, 1, 1),
        list_price=6000.0,
        selling_platform=item_enums.SellingPlatform.MERCARI,
        sale_date=date(2026, 1, 2),
        sale_total=5500.0,
        shipping=230.0,
        sale_fee=550.0,
        jpy_exchange_rate=1.0,
    )
    db_session.add(item)
    db_session.flush()

    response = client.get('/items_view')
    assert '¥5,500' in response.text
    assert '$5,500.00' not in response.text


@pytest.mark.usefixtures('items_for_totals')
def test_view_items_shows_totals_for_all_items(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routers, 'TABLE_CHUNK_SIZE', 1)
    response = client.get('/items_view')

    row = totals_row(response.text)
    for total in ('¥3,000', '¥6,200', '$100.00', '¥12,000', '¥10,000', '500.0%'):
        assert total in row


@pytest.mark.usefixtures('items_for_totals')
def test_view_items_shows_totals_for_search_results_only(
    client: TestClient,
) -> None:
    response = client.get('/items_view', params={'name': 'Alpha'})

    row = totals_row(response.text)
    for total in ('¥1,000', '¥3,000', '¥4,200'):
        assert total in row
    assert '¥6,200' not in row
    assert '¥12,000' not in row


def test_items_lookup_search_form_has_every_search_field(client: TestClient) -> None:
    response = client.get('/items_lookup')

    field_names = set(re.findall(r'<(?:input|select)[^>]*name="(\w+)"', response.text))
    assert field_names - {'selection_mode', 'show_limit'} == set(schemas.ItemSearch.model_fields)


def test_items_lookup_shows_no_totals(client: TestClient) -> None:
    response = client.get('/items_lookup')
    assert 'totals-table' not in response.text


@pytest.mark.parametrize(
    ('name', 'sprite'),
    [
        pytest.param('Delibird', 'delibird', id='single_pokemon'),
        pytest.param("Blaine's Moltres", 'moltres', id='trainer_owned_pokemon'),
    ],
)
def test_view_items_shows_pokemon_sprite(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
    name: str,
    sprite: str,
) -> None:
    db_session.add(item_factory.get(name=name))
    db_session.flush()

    response = client.get('/items_view')
    assert f'/static/img/sprites/{sprite}.png' in response.text


@pytest.mark.parametrize(
    'name',
    [
        pytest.param('Booster Box', id='not_a_pokemon'),
        pytest.param('Pikachu, Raichu', id='multiple_pokemon'),
    ],
)
def test_view_items_shows_no_sprite(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
    name: str,
) -> None:
    db_session.add(item_factory.get(name=name))
    db_session.flush()

    response = client.get('/items_view')
    assert '/static/img/sprites/' not in response.text


@pytest.mark.parametrize(
    ('value', 'expected'),
    [
        pytest.param(None, '', id='none'),
        pytest.param(20.87, '20.9%', id='rounds_to_one_decimal'),
        pytest.param(9999.9, '9999.9%', id='upper_limit'),
        pytest.param(1604300.0, '9999.9%', id='above_upper_limit_clamped'),
        pytest.param(9999.96, '9999.9%', id='rounds_above_upper_limit_clamped'),
        pytest.param(-999.9, '-999.9%', id='lower_limit'),
        pytest.param(-1500.0, '-999.9%', id='below_lower_limit_clamped'),
        pytest.param(-0.04, '0.0%', id='negative_rounding_to_zero_has_no_sign'),
    ],
)
def test_format_net_percent(value: float | None, expected: str) -> None:
    assert routers.format_net_percent(value) == expected


@pytest.mark.parametrize(
    ('value', 'expected'),
    [
        pytest.param(None, '', id='none'),
        pytest.param(33.333, '33.3%', id='rounds_to_one_decimal'),
        pytest.param(66.67, '66.7%', id='rounds_up'),
        pytest.param(100.0, '100.0%', id='whole_number_keeps_decimal'),
    ],
)
def test_format_percent(value: float | None, expected: str) -> None:
    assert routers.format_percent(value) == expected


@pytest.mark.parametrize(
    ('language', 'expected'),
    [
        pytest.param(None, '', id='none'),
        pytest.param(item_enums.Language.ENGLISH, '🇬🇧', id='english'),
        pytest.param(item_enums.Language.CHINESE_TRADITIONAL, '🇹🇼', id='chinese_traditional'),
        pytest.param(item_enums.Language.SPANISH, '🇪🇸', id='spanish'),
        pytest.param(item_enums.Language.LATIN_AMERICAN, '🇲🇽', id='latin_american'),
    ],
)
def test_format_language_flag(language: item_enums.Language | None, expected: str) -> None:
    assert routers.format_language_flag(language) == expected


def test_language_flags_covers_every_language() -> None:
    assert set(routers.LANGUAGE_FLAGS) == set(item_enums.Language)


def test_submit_edit_item_rejected_edit_keeps_entered_values(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = closed_item(item_factory)
    item.details = 'ORIGINAL'
    db_session.add(item)
    db_session.flush()

    response = client.post(
        f'/edit/{item.id}',
        data={'status': 'SUBMITTED', 'details': 'EDITED'},
        follow_redirects=False,
    )
    assert response.status_code == 200
    shown_form, original_values = response.text.split('<template id="original-form-values">')
    assert 'value="EDITED"' in shown_form
    assert 'value="ORIGINAL"' in original_values


def test_submit_edit_item_rejected_edit_marks_invalid_fields(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = closed_item(item_factory)
    db_session.add(item)
    db_session.flush()

    response = client.post(
        f'/edit/{item.id}',
        data={'status': 'SUBMITTED'},
        follow_redirects=False,
    )
    shown_form, original_values = response.text.split('<template id="original-form-values">')
    marked = re.findall(r'name="(\w+)"[^>]*aria-invalid="true"', shown_form)
    assert marked == ['status', 'intent']
    assert 'aria-invalid' not in original_values


def test_submit_edit_item_setting_purchase_grading_company_to_raw_alone_shows_error(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(idx=1, **purchase_grading(9.0))
    db_session.add(item)
    db_session.flush()

    response = client.post(
        f'/edit/{item.id}',
        data={'purchase_grading_company': 'RAW'},
        follow_redirects=False,
    )
    assert response.status_code == 200
    shown_form = response.text.split('<template id="original-form-values">')[0]
    marked = re.findall(r'name="(\w+)"[^>]*aria-invalid="true"', shown_form)
    assert marked == ['purchase_grading_company', 'purchase_grade', 'purchase_cert']
    db_session.refresh(item)
    assert item.purchase_grading_company == item_enums.GradingCompany.PSA


def test_view_items_edit_and_delete_links_carry_search_query(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get(name='MATCH')
    db_session.add(item)
    db_session.flush()

    response = client.get('/items_view', params={'name': 'MATCH', 'show_limit': 50})
    assert f'href="/edit/{item.id}?return_query=name%3DMATCH%26show_limit%3D50"' in response.text
    assert f'href="/delete/{item.id}?return_query=name%3DMATCH%26show_limit%3D50"' in response.text


def test_view_items_edit_link_has_no_return_query_without_search(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get()
    db_session.add(item)
    db_session.flush()

    response = client.get('/items_view')
    assert f'href="/edit/{item.id}"' in response.text


def test_open_edit_item_form_links_back_to_search(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get()
    db_session.add(item)
    db_session.flush()

    response = client.get(f'/edit/{item.id}', params={'return_query': 'name=MATCH&skip=0'})
    assert f'action="/edit/{item.id}?return_query=name%3DMATCH%26skip%3D0"' in response.text
    assert 'href="/items_view?name=MATCH&amp;skip=0" class="btn btn-link">Cancel' in response.text


def test_submit_edit_item_redirects_to_search(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get()
    db_session.add(item)
    db_session.flush()

    response = client.post(
        f'/edit/{item.id}',
        params={'return_query': 'name=MATCH&skip=0'},
        data={'name': 'MATCH'},
        follow_redirects=False,
    )
    assert response.headers['location'] == '/items_view?name=MATCH&skip=0'


def test_submit_edit_item_rejected_edit_keeps_return_query(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = closed_item(item_factory)
    db_session.add(item)
    db_session.flush()

    response = client.post(
        f'/edit/{item.id}',
        params={'return_query': 'name=MATCH'},
        data={'status': 'SUBMITTED'},
        follow_redirects=False,
    )
    assert response.status_code == 200
    assert f'action="/edit/{item.id}?return_query=name%3DMATCH"' in response.text


def test_delete_item_redirects_to_search(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    item = item_factory.get()
    db_session.add(item)
    db_session.flush()

    response = client.get(
        f'/delete/{item.id}',
        params={'return_query': 'name=MATCH'},
        follow_redirects=False,
    )
    assert response.headers['location'] == '/items_view?name=MATCH'


def test_read_root_links_to_analytics(client: TestClient) -> None:
    assert 'href="/analytics"' in client.get('/').text


def test_view_analytics(client: TestClient) -> None:
    response = client.get('/analytics')
    assert response.status_code == 200


def test_view_analytics_links_to_purchase_breakdowns(client: TestClient) -> None:
    assert 'href="/purchase_breakdowns"' in client.get('/analytics').text


def test_view_purchase_breakdowns_without_items(client: TestClient) -> None:
    assert client.get('/purchase_breakdowns').status_code == 200


def test_view_purchase_breakdowns_links_to_yearly_purchases_by_era(client: TestClient) -> None:
    assert 'href="/yearly_purchases_by_era"' in client.get('/purchase_breakdowns').text


def test_view_purchase_breakdowns_contains_status_totals(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    db_session.add(item_factory.get(status=item_enums.Status.VAULT, purchase_price=1234))
    db_session.flush()

    assert (
        '{"amount": 1234, "count": 1, "label": "Vault"}' in client.get('/purchase_breakdowns').text
    )


def test_view_yearly_purchases_by_era_without_items(client: TestClient) -> None:
    assert client.get('/yearly_purchases_by_era').status_code == 200


def test_view_yearly_purchases_by_era_contains_totals(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    db_session.add(
        item_factory.get(
            set_name='Not A Set',
            language=item_enums.Language.JAPANESE,
            purchase_price=1234,
        ),
    )
    db_session.flush()

    response = client.get('/yearly_purchases_by_era')

    assert '{"key": "none", "label": "None", "purchases": [1234]}' in response.text


def test_view_analytics_links_to_profit_breakdowns(client: TestClient) -> None:
    assert 'href="/profit_breakdowns"' in client.get('/analytics').text


def test_view_profit_breakdowns_without_items(client: TestClient) -> None:
    assert client.get('/profit_breakdowns').status_code == 200


def test_view_profit_breakdowns_contains_era_percent(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    db_session.add(closed_item(item_factory))
    db_session.flush()

    assert '"percent": 32900.0' in client.get('/profit_breakdowns').text


def test_analytics_data_returns_a_value_per_label(
    client: TestClient,
    db_session: Session,
    item_factory: ItemFactory,
) -> None:
    today = date.today()  # noqa: DTZ011
    item = closed_item(item_factory)
    item.purchase_date = today
    item.sale_date = today
    db_session.add(item)
    db_session.flush()

    response = client.get('/analytics_data', params={'period': 'year', 'columns': 12})

    assert response.json() == {
        'labels': [str(today.year)],
        'purchases': [1000],
        'sales': [330000],
        'profit_on_sales': [329000],
        'profit_loss': [329000],
        'grading_fees': [0],
        'profit_loss_after_fees': [329000],
        'misc': [0],
    }


@pytest.mark.parametrize(
    'params',
    [
        pytest.param({'columns': 0}, id='no_columns'),
        pytest.param({'columns': routers.MAX_ANALYTICS_COLUMNS + 1}, id='too_many_columns'),
        pytest.param({'period': 'week'}, id='unknown_period'),
    ],
)
def test_analytics_data_rejects_invalid_params(
    client: TestClient,
    params: dict[str, str | int],
) -> None:
    assert client.get('/analytics_data', params=params).status_code == 422
