from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from src import (
    item_enums,
    schemas,
)

from .conftest import (
    ItemBaseFactory,
    ItemCreateFactory,
    purchase_grading,
)


@pytest.mark.parametrize(
    ('field', 'input_value', 'expected_value'),
    [
        pytest.param('name', 'kari', 'kari', id='string_field_not_empty'),
        pytest.param('purchase_price', 5, 5, id='int_field_not_empty'),
        pytest.param('list_price', 5.0, 5.0, id='float_field_not_empty'),
        pytest.param(
            'category',
            item_enums.Category.BOX,
            item_enums.Category.BOX,
            id='enum_field_not_empty',
        ),
        pytest.param(
            'purchase_date',
            date(1999, 12, 31),
            date(1999, 12, 31),
            id='date_field_not_empty',
        ),
        pytest.param('group_discount', False, False, id='excluded_field'),
    ],
)
def test_item_base_empty_str_to_none_validator(
    item_base_factory: ItemBaseFactory,
    field: str,
    input_value: str | float | date | item_enums.Category | bool,
    expected_value: str | float | date | item_enums.Category | bool,
) -> None:
    field_settings: dict[str, Any] = {
        field: input_value,
        'status': item_enums.Status.LISTED,
        'intent': item_enums.Intent.SELL,
        'list_date': date(2025, 5, 5),
        'list_type': item_enums.ListingType.FIXED,
    }
    if 'list_price' not in field_settings:
        field_settings['list_price'] = 1.0
    item = item_base_factory.get(**field_settings)
    actual_value = getattr(item, field)
    assert actual_value == expected_value


@pytest.mark.parametrize(
    ('input_value', 'expected_value'),
    [
        pytest.param('', [], id='empty_string'),
        pytest.param([], [], id='empty_list'),
        pytest.param(
            'UNLIMITED,CRYSTAL',
            [item_enums.Qualifier.UNLIMITED, item_enums.Qualifier.CRYSTAL],
            id='str_input',
        ),
        pytest.param(
            [item_enums.Qualifier.UNLIMITED, item_enums.Qualifier.CRYSTAL],
            [item_enums.Qualifier.UNLIMITED, item_enums.Qualifier.CRYSTAL],
            id='list_input',
        ),
    ],
)
def test_item_base_parse_qualifiers_validator(
    item_base_factory: ItemBaseFactory,
    input_value: str | list[item_enums.Qualifier],
    expected_value: list[item_enums.Qualifier],
) -> None:
    item = item_base_factory.get(qualifiers=input_value)  # type: ignore[arg-type]
    actual_value = item.qualifiers
    assert actual_value == expected_value


def test_item_base_parse_qualifiers_wrong_type_input(item_base_factory: ItemBaseFactory) -> None:
    with pytest.raises(ValidationError) as e:
        item_base_factory.get(qualifiers=5)  # type: ignore[arg-type]
    error_msg = e.value.errors()[0]['msg']
    assert 'Qualifiers must be provided as str or list[Qualifier]' in error_msg


def test_item_create_list_date_not_before_purchase_date(
    item_create_factory: ItemCreateFactory,
) -> None:
    item_create_factory.get(
        purchase_date=date(2025, 5, 5),
        status=item_enums.Status.LISTED,
        list_date=date(2025, 5, 6),
        selling_platform=item_enums.SellingPlatform.EBAY,
        list_price=1.0,
        list_type=item_enums.ListingType.FIXED,
    )


def test_item_create_list_date_before_purchase_date(
    item_create_factory: ItemCreateFactory,
) -> None:
    with pytest.raises(ValidationError) as e:
        item_create_factory.get(
            purchase_date=date(2025, 5, 5),
            status=item_enums.Status.LISTED,
            list_date=date(2025, 5, 4),
            selling_platform=item_enums.SellingPlatform.EBAY,
            list_price=1.0,
            list_type=item_enums.ListingType.FIXED,
        )
    error_msg = e.value.errors()[0]['msg']
    assert (
        'Listing date cannot be before purchase date (got listing date: 2025-05-04, '
        'purchase date: 2025-05-05)'
    ) in error_msg


def test_item_create_sale_date_not_before_list_date(
    item_create_factory: ItemCreateFactory,
) -> None:
    item_create_factory.get(
        purchase_date=date(2025, 5, 5),
        status=item_enums.Status.CLOSED,
        selling_platform=item_enums.SellingPlatform.EBAY,
        list_date=date(2025, 5, 6),
        list_price=1.0,
        list_type=item_enums.ListingType.FIXED,
        sale_date=date(2025, 5, 6),
        sale_total=1.0,
        shipping=0.0,
        sale_fee=0.0,
        jpy_exchange_rate=100,
    )


def test_item_create_sale_date_before_list_date(item_create_factory: ItemCreateFactory) -> None:
    with pytest.raises(ValidationError) as e:
        item_create_factory.get(
            purchase_date=date(2025, 5, 5),
            status=item_enums.Status.CLOSED,
            selling_platform=item_enums.SellingPlatform.EBAY,
            list_date=date(2025, 5, 6),
            list_price=1.0,
            list_type=item_enums.ListingType.FIXED,
            sale_date=date(2025, 5, 5),
            sale_total=1.0,
            shipping=0.0,
            sale_fee=0.0,
            jpy_exchange_rate=100,
        )
    error_msg = e.value.errors()[0]['msg']
    assert (
        'Sale date cannot be before listing date (got sale date: 2025-05-05, '
        'listing date: 2025-05-06)'
    ) in error_msg


def test_submission_return_date_not_before_submission_date() -> None:
    schemas.SubmissionBase(
        submission_date=date(2026, 1, 10),
        return_date=date(2026, 1, 10),
    )


def test_submission_return_date_before_submission_date() -> None:
    with pytest.raises(ValidationError, match='Return date cannot be before submission date'):
        schemas.SubmissionBase(
            submission_date=date(2026, 1, 10),
            return_date=date(2026, 1, 5),
        )


def test_submission_break_even_date_not_before_return_date() -> None:
    schemas.SubmissionBase(
        submission_date=date(2026, 1, 10),
        return_date=date(2026, 1, 10),
        break_even_date=date(2026, 1, 10),
    )


def test_submission_break_even_date_before_return_date() -> None:
    with pytest.raises(ValidationError, match='Break even date cannot be before return date'):
        schemas.SubmissionBase(
            submission_date=date(2026, 1, 10),
            return_date=date(2026, 1, 10),
            break_even_date=date(2026, 1, 5),
        )


def test_check_required_fields_based_on_status_no_error(
    item_create_factory: ItemCreateFactory,
) -> None:
    item_create_factory.get(
        purchase_date=date(2025, 5, 5),
        status=item_enums.Status.CLOSED,
        selling_platform=item_enums.SellingPlatform.EBAY,
        list_date=date(2025, 5, 6),
        list_price=1.0,
        list_type=item_enums.ListingType.FIXED,
        sale_date=date(2025, 5, 6),
        sale_total=1.0,
        shipping=0.0,
        sale_fee=0.0,
        jpy_exchange_rate=100,
    )


def test_check_required_fields_based_on_status_error_case(
    item_create_factory: ItemCreateFactory,
) -> None:
    with pytest.raises(ValidationError) as e:
        item_create_factory.get(
            purchase_date=date(2025, 5, 5),
            status=item_enums.Status.CLOSED,
            selling_platform=item_enums.SellingPlatform.EBAY,
            list_date=date(2025, 5, 6),
            list_price=1.0,
            list_type=item_enums.ListingType.FIXED,
            sale_date=date(2025, 5, 6),
            sale_total=None,
            shipping=0.0,
            sale_fee=0.0,
            jpy_exchange_rate=100,
        )
    error_msg = e.value.errors()[0]['msg']
    assert "Status CLOSED requires the following missing fields: ['sale_total']" in error_msg


def test_check_required_fields_based_on_status_closed_requires_selling_platform(
    item_create_factory: ItemCreateFactory,
) -> None:
    with pytest.raises(ValidationError) as e:
        item_create_factory.get(
            purchase_date=date(2025, 5, 5),
            status=item_enums.Status.CLOSED,
            selling_platform=None,
            list_date=date(2025, 5, 6),
            list_price=1.0,
            list_type=item_enums.ListingType.FIXED,
            sale_date=date(2025, 5, 6),
            sale_total=1.0,
            shipping=0.0,
            sale_fee=0.0,
            jpy_exchange_rate=100,
        )
    error_msg = e.value.errors()[0]['msg']
    assert "Status CLOSED requires the following missing fields: ['selling_platform']" in error_msg


def test_check_required_null_fields_based_on_status_no_error(
    item_create_factory: ItemCreateFactory,
) -> None:
    item_create_factory.get(
        purchase_date=date(2025, 5, 5),
        status=item_enums.Status.SUBMITTED,
        intent=item_enums.Intent.GRADE,
    )


def test_check_required_null_fields_based_on_status_error_case(
    item_create_factory: ItemCreateFactory,
) -> None:
    with pytest.raises(ValidationError) as e:
        item_create_factory.get(
            purchase_date=date(2025, 5, 5),
            status=item_enums.Status.SUBMITTED,
            intent=item_enums.Intent.GRADE,
            list_date=date(2025, 5, 6),
        )
    error_msg = e.value.errors()[0]['msg']
    assert "Status SUBMITTED requires the following fields to be null: ['list_date']" in error_msg


def test_appropriate_listing_type_no_error_no_listing(
    item_create_factory: ItemCreateFactory,
) -> None:
    item_create_factory.get(
        purchase_date=date(2025, 5, 5),
        status=item_enums.Status.STORAGE,
        list_type=item_enums.ListingType.NO_LIST,
    )


def test_appropriate_listing_type_no_error_is_listed(
    item_create_factory: ItemCreateFactory,
) -> None:
    item_create_factory.get(
        purchase_date=date(2025, 5, 5),
        status=item_enums.Status.LISTED,
        list_type=item_enums.ListingType.FIXED,
        list_date=date(2025, 5, 6),
        selling_platform=item_enums.SellingPlatform.EBAY,
        list_price=1.0,
    )


def test_appropriate_listing_type_no_error_is_closed(
    item_create_factory: ItemCreateFactory,
) -> None:
    item_create_factory.get(
        purchase_date=date(2025, 5, 5),
        status=item_enums.Status.CLOSED,
        selling_platform=item_enums.SellingPlatform.EBAY,
        list_type=item_enums.ListingType.AUCTION,
        list_date=date(2025, 5, 6),
        list_price=1.0,
        sale_date=date(2025, 5, 6),
        sale_total=1.0,
        sale_fee=0.1,
        shipping=0.1,
        jpy_exchange_rate=150.0,
    )


def test_appropriate_listing_type_listing_error(item_create_factory: ItemCreateFactory) -> None:
    with pytest.raises(
        ValidationError,
        match='Item cannot have list_type of NO_LIST if listed or sold',
    ):
        item_create_factory.get(
            purchase_date=date(2025, 5, 5),
            status=item_enums.Status.LISTED,
            list_type=item_enums.ListingType.NO_LIST,
            list_date=date(2025, 5, 6),
            selling_platform=item_enums.SellingPlatform.EBAY,
            list_price=1.0,
        )


def test_appropriate_listing_type_storage_error(item_create_factory: ItemCreateFactory) -> None:
    with pytest.raises(
        ValidationError,
        match='Item cannot have a list_type other than NO_LIST if not listed or sold',
    ):
        item_create_factory.get(
            purchase_date=date(2025, 5, 5),
            status=item_enums.Status.STORAGE,
            list_type=item_enums.ListingType.FIXED,
        )


def test_appropriate_group_discount_no_discount(item_create_factory: ItemCreateFactory) -> None:
    item_create_factory.get(group_discount=False)


def test_appropriate_group_discount_no_error(item_create_factory: ItemCreateFactory) -> None:
    item_create_factory.get(
        purchase_date=date(2025, 5, 5),
        status=item_enums.Status.CLOSED,
        selling_platform=item_enums.SellingPlatform.EBAY,
        intent=item_enums.Intent.SELL,
        list_type=item_enums.ListingType.AUCTION,
        list_date=date(2025, 5, 6),
        list_price=1.0,
        sale_date=date(2025, 5, 6),
        sale_total=1.0,
        sale_fee=0.1,
        shipping=0.1,
        jpy_exchange_rate=150.0,
        group_discount=True,
    )


def test_appropriate_group_discount_error(item_create_factory: ItemCreateFactory) -> None:
    with pytest.raises(
        ValidationError,
        match='Group discount cannot be assigned to an unsold item',
    ):
        item_create_factory.get(
            status=item_enums.Status.STORAGE,
            group_discount=True,
        )


def test_audit_target_allowed_in_storage(item_create_factory: ItemCreateFactory) -> None:
    item = item_create_factory.get(
        status=item_enums.Status.VAULT,
        audit_target=True,
    )
    assert item.audit_target is True


def test_audit_target_allowed_when_listed(item_create_factory: ItemCreateFactory) -> None:
    item = item_create_factory.get(
        purchase_date=date(2025, 5, 5),
        status=item_enums.Status.LISTED,
        intent=item_enums.Intent.SELL,
        list_type=item_enums.ListingType.AUCTION,
        list_date=date(2025, 5, 6),
        selling_platform=item_enums.SellingPlatform.EBAY,
        list_price=1.0,
        audit_target=True,
    )
    assert item.audit_target is True


def test_audit_target_allowed_when_closed(item_create_factory: ItemCreateFactory) -> None:
    item = item_create_factory.get(
        purchase_date=date(2025, 5, 5),
        status=item_enums.Status.CLOSED,
        selling_platform=item_enums.SellingPlatform.EBAY,
        intent=item_enums.Intent.SELL,
        list_type=item_enums.ListingType.AUCTION,
        list_date=date(2025, 5, 6),
        list_price=1.0,
        sale_date=date(2025, 5, 6),
        sale_total=1.0,
        sale_fee=0.1,
        shipping=0.1,
        jpy_exchange_rate=150.0,
        audit_target=True,
    )
    assert item.audit_target is True


def test_appropriate_status_based_on_intent_no_error(
    item_create_factory: ItemCreateFactory,
) -> None:
    item_create_factory.get(
        status=item_enums.Status.SUBMITTED,
        intent=item_enums.Intent.GRADE,
    )


def test_appropriate_status_based_on_intent_error_case(
    item_create_factory: ItemCreateFactory,
) -> None:
    with pytest.raises(
        ValidationError,
        match='Item can not have status of SUBMITTED with intent of SELL',
    ):
        item_create_factory.get(
            status=item_enums.Status.SUBMITTED,
            intent=item_enums.Intent.SELL,
        )


def test_item_create_parses_form_string_values() -> None:
    item = schemas.ItemCreate.model_validate(
        {
            'name': 'Golem',
            'set_name': 'Split Earth',
            'category': 'CARD',
            'language': 'JAPANESE',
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
    )
    assert item.category == item_enums.Category.CARD
    assert item.language == item_enums.Language.JAPANESE
    assert item.qualifiers == [item_enums.Qualifier.UNLIMITED, item_enums.Qualifier.CRYSTAL]
    assert item.details is None
    assert item.purchase_date == date(2025, 5, 5)
    assert item.purchase_price == 1000
    assert item.purchase_grade is None
    assert item.audit_target is True
    assert item.group_discount is False


def test_item_create_qualifiers_default_to_empty(
    item_create_factory: ItemCreateFactory,
) -> None:
    item = item_create_factory.get()
    assert item.qualifiers == []


def test_item_update_empty_required_value_is_kept_as_none() -> None:
    update = schemas.ItemUpdate.model_validate(
        {
            'name': 'Golem',
            'set_name': '',
            'status': 'STORAGE',
        },
    )
    assert update.to_model_kwargs() == {
        'name': 'Golem',
        'set_name': None,
        'status': item_enums.Status.STORAGE,
    }


def test_item_update_empty_optional_value_clears_field() -> None:
    update = schemas.ItemUpdate.model_validate({'purchase_grade': '', 'sale_total': ''})
    assert update.to_model_kwargs() == {
        'purchase_grade': None,
        'sale_total': None,
    }


def test_item_update_omits_fields_that_were_not_supplied() -> None:
    update = schemas.ItemUpdate(status=item_enums.Status.SUBMITTED)
    assert update.to_model_kwargs() == {'status': item_enums.Status.SUBMITTED}


def test_item_update_none_clears_field() -> None:
    update = schemas.ItemUpdate(list_price=None)
    assert update.to_model_kwargs() == {'list_price': None}


def test_item_update_checked_checkbox_sets_true() -> None:
    update = schemas.ItemUpdate.model_validate({'audit_target': 'on'})
    assert update.audit_target is True
    assert update.group_discount is False
    assert update.cracked_from_purchase is False


def test_item_search_parses_query_string_values() -> None:
    search = schemas.ItemSearch.model_validate(
        {
            'name': 'Golem',
            'category': 'CARD',
            'language': 'JAPANESE',
            'qualifiers': ['UNLIMITED', 'CRYSTAL'],
            'grading_company': 'PSA',
            'purchase_date_min': '2025-05-05',
            'purchase_price_max': '1000',
            'cracked_from_purchase': 'true',
            'net_percent_min': '50',
        },
    )
    assert search.name == 'Golem'
    assert search.category == item_enums.Category.CARD
    assert search.language == item_enums.Language.JAPANESE
    assert search.qualifiers == [item_enums.Qualifier.UNLIMITED, item_enums.Qualifier.CRYSTAL]
    assert search.grading_company == item_enums.GradingCompany.PSA
    assert search.purchase_date_min == date(2025, 5, 5)
    assert search.purchase_price_max == 1000
    assert search.cracked_from_purchase is True
    assert search.net_percent_min == 50.0


def test_item_search_treats_empty_values_as_unset() -> None:
    search = schemas.ItemSearch.model_validate(
        {
            'name': '',
            'set_name': 'Jungle',
            'category': '',
            'purchase_price_min': '',
        },
    )
    assert search.model_dump(exclude_unset=True) == {'set_name': 'Jungle'}


def test_item_search_invalid_enum_name() -> None:
    with pytest.raises(ValidationError, match='Invalid Category: Bulbasaur'):
        schemas.ItemSearch.model_validate({'category': 'Bulbasaur'})


def test_item_search_parses_no_qualifiers_checkbox() -> None:
    search = schemas.ItemSearch.model_validate({'no_qualifiers': 'true'})

    assert search.no_qualifiers is True


def test_grading_record_search_parses_query_string_values() -> None:
    search = schemas.GradingRecordSearch.model_validate(
        {
            'name': 'Golem',
            'qualifiers': ['CRYSTAL'],
            'submission_number': '12',
            'submission_company': 'PSA',
            'submission_date_min': '2025-05-05',
            'is_cracked': 'false',
            'grade_min': '9.5',
            'net_jpy_min': '-500',
        },
    )
    assert search.name == 'Golem'
    assert search.qualifiers == [item_enums.Qualifier.CRYSTAL]
    assert search.submission_number == 12
    assert search.submission_company == item_enums.GradingCompany.PSA
    assert search.submission_date_min == date(2025, 5, 5)
    assert search.is_cracked is False
    assert search.grade_min == 9.5
    assert search.net_jpy_min == -500


def test_grading_record_search_treats_empty_values_as_unset() -> None:
    search = schemas.GradingRecordSearch.model_validate(
        {'name': '', 'submission_number': '3', 'submission_company': ''},
    )
    assert search.model_dump(exclude_unset=True) == {'submission_number': 3}


def test_item_search_no_qualifiers_with_qualifiers_rejected() -> None:
    with pytest.raises(ValidationError, match='no qualifiers and specific qualifiers'):
        schemas.ItemSearch.model_validate(
            {'no_qualifiers': 'true', 'qualifiers': ['FIRST_EDITION']},
        )


@pytest.mark.parametrize(
    'status',
    [
        pytest.param(item_enums.Status.STORAGE, id='storage'),
        pytest.param(item_enums.Status.VAULT, id='vault'),
        pytest.param(item_enums.Status.ORDER, id='order'),
    ],
)
def test_appropriate_status_based_on_intent_resub_allowed_statuses(
    item_create_factory: ItemCreateFactory,
    status: item_enums.Status,
) -> None:
    item_create_factory.get(status=status, intent=item_enums.Intent.RESUB, **purchase_grading(9.0))


def test_appropriate_status_based_on_intent_resub_listed_rejected(
    item_create_factory: ItemCreateFactory,
) -> None:
    with pytest.raises(
        ValidationError,
        match='Item can not have status of LISTED with intent of RESUB',
    ):
        item_create_factory.get(
            status=item_enums.Status.LISTED,
            intent=item_enums.Intent.RESUB,
            **purchase_grading(9.0),
            list_price=10.0,
            list_type=item_enums.ListingType.FIXED,
            list_date=date(2025, 6, 1),
            selling_platform=item_enums.SellingPlatform.EBAY,
        )


def test_appropriate_status_based_on_intent_resub_submitted_rejected(
    item_create_factory: ItemCreateFactory,
) -> None:
    with pytest.raises(
        ValidationError,
        match='Item can not have status of SUBMITTED with intent of RESUB',
    ):
        item_create_factory.get(
            status=item_enums.Status.SUBMITTED,
            intent=item_enums.Intent.RESUB,
            **purchase_grading(9.0),
        )


@pytest.mark.parametrize(
    ('purchase_grading_company', 'purchase_grade', 'purchase_cert'),
    [
        pytest.param(item_enums.GradingCompany.RAW, None, None, id='raw'),
        pytest.param(item_enums.GradingCompany.PSA, 9.0, 12345678, id='graded'),
    ],
)
def test_purchase_grading_fields_all_set_or_all_null_ok(
    item_create_factory: ItemCreateFactory,
    purchase_grading_company: item_enums.GradingCompany,
    purchase_grade: float | None,
    purchase_cert: int | None,
) -> None:
    item_create_factory.get(
        purchase_grading_company=purchase_grading_company,
        purchase_grade=purchase_grade,
        purchase_cert=purchase_cert,
    )


@pytest.mark.parametrize(
    ('purchase_grading_company', 'purchase_grade', 'purchase_cert'),
    [
        pytest.param(item_enums.GradingCompany.RAW, 9.0, 12345678, id='raw_with_grade_and_cert'),
        pytest.param(item_enums.GradingCompany.RAW, 9.0, None, id='raw_with_grade'),
        pytest.param(item_enums.GradingCompany.RAW, None, 12345678, id='raw_with_cert'),
        pytest.param(item_enums.GradingCompany.PSA, None, None, id='company_only'),
        pytest.param(item_enums.GradingCompany.PSA, 9.0, None, id='missing_cert'),
        pytest.param(item_enums.GradingCompany.PSA, None, 12345678, id='missing_grade'),
    ],
)
def test_purchase_grading_fields_all_set_or_all_null_rejected(
    item_create_factory: ItemCreateFactory,
    purchase_grading_company: item_enums.GradingCompany,
    purchase_grade: float | None,
    purchase_cert: int | None,
) -> None:
    with pytest.raises(
        ValidationError,
        match='Purchase grading company, grade, and cert must all be set, or all be none',
    ):
        item_create_factory.get(
            purchase_grading_company=purchase_grading_company,
            purchase_grade=purchase_grade,
            purchase_cert=purchase_cert,
        )


def test_item_create_listed_without_selling_platform_rejected(
    item_create_factory: ItemCreateFactory,
) -> None:
    with pytest.raises(
        ValidationError,
        match=r"Status LISTED requires the following missing fields: \['selling_platform'\]",
    ):
        item_create_factory.get(
            status=item_enums.Status.LISTED,
            list_price=10.0,
            list_type=item_enums.ListingType.FIXED,
            list_date=date(2025, 6, 1),
        )


def test_item_create_closed_with_selling_platform_allowed(
    item_create_factory: ItemCreateFactory,
) -> None:
    item = item_create_factory.get(
        status=item_enums.Status.CLOSED,
        list_type=item_enums.ListingType.AUCTION,
        list_date=date(2025, 5, 6),
        list_price=1.0,
        selling_platform=item_enums.SellingPlatform.EBAY,
        sale_date=date(2025, 5, 6),
        sale_total=1.0,
        sale_fee=0.1,
        shipping=0.1,
        jpy_exchange_rate=150.0,
    )
    assert item.selling_platform == item_enums.SellingPlatform.EBAY


@pytest.mark.parametrize(
    'status',
    [
        pytest.param(item_enums.Status.STORAGE, id='storage'),
        pytest.param(item_enums.Status.VAULT, id='vault'),
        pytest.param(item_enums.Status.ORDER, id='order'),
    ],
)
def test_item_create_selling_platform_on_unlisted_status_rejected(
    item_create_factory: ItemCreateFactory,
    status: item_enums.Status,
) -> None:
    with pytest.raises(
        ValidationError,
        match=rf'Status {status.name} requires the following fields to be null: '
        r"\['selling_platform'\]",
    ):
        item_create_factory.get(
            status=status,
            selling_platform=item_enums.SellingPlatform.EBAY,
        )


@pytest.mark.parametrize(
    'platform',
    [pytest.param(p, id=p.name.lower()) for p in item_enums.SellingPlatform],
)
def test_item_search_parses_selling_platform(platform: item_enums.SellingPlatform) -> None:
    search = schemas.ItemSearch.model_validate({'selling_platform': platform.name})

    assert search.selling_platform == platform


@pytest.mark.parametrize(
    ('selling_platform', 'jpy_exchange_rate'),
    [
        pytest.param(item_enums.SellingPlatform.MERCARI, 1.0, id='jpy_sale_rate_1'),
        pytest.param(item_enums.SellingPlatform.EBAY, 150.0, id='usd_sale'),
    ],
)
def test_exchange_rate_matches_sale_currency_ok(
    item_create_factory: ItemCreateFactory,
    selling_platform: item_enums.SellingPlatform,
    jpy_exchange_rate: float,
) -> None:
    item_create_factory.get(
        status=item_enums.Status.CLOSED,
        list_type=item_enums.ListingType.FIXED,
        list_date=date(2025, 5, 6),
        list_price=1.0,
        selling_platform=selling_platform,
        sale_date=date(2025, 5, 6),
        sale_total=1.0,
        sale_fee=0.1,
        shipping=0.1,
        jpy_exchange_rate=jpy_exchange_rate,
    )


@pytest.mark.parametrize(
    ('selling_platform', 'jpy_exchange_rate', 'match'),
    [
        pytest.param(
            item_enums.SellingPlatform.MERCARI,
            150.0,
            r'Items sold in JPY must have an exchange rate of 1 \(got 150.0\)',
            id='jpy_sale_with_usd_rate',
        ),
        pytest.param(
            item_enums.SellingPlatform.EBAY,
            1.0,
            'Items sold in USD cannot have an exchange rate of 1',
            id='usd_sale_with_rate_1',
        ),
    ],
)
def test_exchange_rate_matches_sale_currency_rejected(
    item_create_factory: ItemCreateFactory,
    selling_platform: item_enums.SellingPlatform,
    jpy_exchange_rate: float,
    match: str,
) -> None:
    with pytest.raises(ValidationError, match=match):
        item_create_factory.get(
            status=item_enums.Status.CLOSED,
            list_type=item_enums.ListingType.FIXED,
            list_date=date(2025, 5, 6),
            list_price=1.0,
            selling_platform=selling_platform,
            sale_date=date(2025, 5, 6),
            sale_total=1.0,
            sale_fee=0.1,
            shipping=0.1,
            jpy_exchange_rate=jpy_exchange_rate,
        )
