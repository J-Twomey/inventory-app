import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.sql.operators import eq

from src import (
    item_enums,
    schemas,
    search_filters,
)
from src.models import (
    GradingRecord,
    Item,
    Submission,
)

from .conftest import ItemFactory


def test_build_search_filters_no_special_case() -> None:
    params = {
        'category': item_enums.Category.CARD,
        'language': item_enums.Language.JAPANESE,
    }
    filters = search_filters.build_search_filters(params)

    assert filters[0].left.key == 'category'
    assert filters[0].right.value == item_enums.Category.CARD
    assert filters[0].operator is eq
    assert filters[1].left.key == 'language'
    assert filters[1].right.value == item_enums.Language.JAPANESE
    assert filters[1].operator is eq


def test_build_search_filters_text_fields_compare_lowercased() -> None:
    params = {'name': 'Unown', 'set_name': 'Base Set'}
    filters = search_filters.build_search_filters(params)

    assert filters[0].left.name == 'lower'
    assert next(iter(filters[0].left.clauses)).key == 'name'
    assert filters[0].right.value == 'unown'
    assert filters[0].operator is eq
    assert filters[1].left.name == 'lower'
    assert next(iter(filters[1].left.clauses)).key == 'set_name'
    assert filters[1].right.value == 'base set'
    assert filters[1].operator is eq


def test_build_search_filters_grading_company_adds_filter() -> None:
    params = {
        'category': item_enums.Category.CARD,
        'grading_company': item_enums.GradingCompany.PSA,
    }
    filters = search_filters.build_search_filters(params)

    assert len(filters) == 2


def test_build_search_filters_qualifiers_adds_one_filter_per_qualifier() -> None:
    params = {
        'qualifiers': [item_enums.Qualifier.FIRST_EDITION, item_enums.Qualifier.REVERSE_HOLO],
    }
    filters = search_filters.build_search_filters(params)

    assert len(filters) == 2


def test_build_search_filters_no_qualifiers_adds_filter() -> None:
    filters = search_filters.build_search_filters({'no_qualifiers': True})

    assert len(filters) == 1


def test_build_search_filters_no_qualifiers_false_adds_no_filter() -> None:
    filters = search_filters.build_search_filters({'no_qualifiers': False})

    assert filters == []


@pytest.mark.parametrize(
    ('qualifiers', 'expected'),
    [
        pytest.param([item_enums.Qualifier.FIRST_EDITION], True, id='only_qualifier'),
        pytest.param(
            [item_enums.Qualifier.REVERSE_HOLO, item_enums.Qualifier.FIRST_EDITION],
            True,
            id='among_other_qualifiers',
        ),
        pytest.param([], False, id='no_qualifiers'),
        pytest.param([item_enums.Qualifier.REVERSE_HOLO], False, id='other_qualifier'),
    ],
)
def test_has_qualifier_filter(
    db_session: Session,
    item_factory: ItemFactory,
    qualifiers: list[item_enums.Qualifier],
    *,
    expected: bool,
) -> None:
    item = item_factory.get(qualifiers=qualifiers)
    db_session.add(item)
    db_session.flush()

    keep = search_filters.has_qualifier_filter(item_enums.Qualifier.FIRST_EDITION)
    result = db_session.execute(select(Item).where(keep)).scalars().all()

    assert (item in result) is expected


@pytest.mark.parametrize(
    ('qualifiers', 'expected'),
    [
        pytest.param([], True, id='no_qualifiers'),
        pytest.param([item_enums.Qualifier.FIRST_EDITION], False, id='has_qualifier'),
    ],
)
def test_no_qualifiers_filter(
    db_session: Session,
    item_factory: ItemFactory,
    qualifiers: list[item_enums.Qualifier],
    *,
    expected: bool,
) -> None:
    item = item_factory.get(qualifiers=qualifiers)
    db_session.add(item)
    db_session.flush()

    keep = search_filters.no_qualifiers_filter()
    result = db_session.execute(select(Item).where(keep)).scalars().all()

    assert (item in result) is expected


@pytest.mark.parametrize(
    'search_model',
    [
        pytest.param(schemas.ItemSearch, id='item'),
        pytest.param(schemas.GradingRecordSearch, id='grading_record'),
    ],
)
def test_every_search_field_has_a_column(search_model: type[schemas.SearchBase]) -> None:
    models = (
        search_filters.ITEM_SEARCH_MODELS
        if search_model is schemas.ItemSearch
        else search_filters.GRADING_RECORD_SEARCH_MODELS
    )
    for field in set(search_model.model_fields) - {'qualifiers', 'no_qualifiers', 'in_submission'}:
        base_field = field.removesuffix('_min').removesuffix('_max')
        assert search_filters.search_column(models, base_field) is not None


@pytest.mark.parametrize(
    ('field', 'model'),
    [
        pytest.param('grade', GradingRecord, id='record_field_shared_with_item'),
        pytest.param('submission_date', Submission, id='submission_field'),
        pytest.param('name', Item, id='item_field'),
    ],
)
def test_search_column_grading_record_search(
    field: str,
    model: type[GradingRecord | Submission | Item],
) -> None:
    column = search_filters.search_column(search_filters.GRADING_RECORD_SEARCH_MODELS, field)

    assert column is getattr(model, field)


def test_search_column_unknown_field() -> None:
    with pytest.raises(AttributeError, match='No searchable column named bulbasaur'):
        search_filters.search_column(search_filters.ITEM_SEARCH_MODELS, 'bulbasaur')
