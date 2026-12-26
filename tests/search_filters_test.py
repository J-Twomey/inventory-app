from sqlalchemy.sql.operators import eq

from src import (
    item_enums,
    search_filters,
)

from .conftest import ItemFactory


def test_build_search_filters_no_special_case() -> None:
    params = {
        'category': item_enums.Category.CARD,
        'language': item_enums.Language.JAPANESE,
    }
    filters, post_filters = search_filters.build_search_filters(params)

    assert filters[0].left.key == 'category'
    assert filters[0].right.value == item_enums.Category.CARD
    assert filters[0].operator is eq
    assert filters[1].left.key == 'language'
    assert filters[1].right.value == item_enums.Language.JAPANESE
    assert filters[1].operator is eq
    assert post_filters == []


def test_build_search_filters_text_fields_compare_lowercased() -> None:
    params = {'name': 'Unown', 'set_name': 'Base Set'}
    filters, post_filters = search_filters.build_search_filters(params)

    assert filters[0].left.name == 'lower'
    assert next(iter(filters[0].left.clauses)).key == 'name'
    assert filters[0].right.value == 'unown'
    assert filters[0].operator is eq
    assert filters[1].left.name == 'lower'
    assert next(iter(filters[1].left.clauses)).key == 'set_name'
    assert filters[1].right.value == 'base set'
    assert filters[1].operator is eq
    assert post_filters == []


def test_build_search_filters_grading_company_is_sql_filter() -> None:
    params = {
        'category': item_enums.Category.CARD,
        'grading_company': item_enums.GradingCompany.PSA,
    }
    filters, post_filters = search_filters.build_search_filters(params)

    assert filters[0].left.key == 'category'
    assert filters[0].right.value == item_enums.Category.CARD
    assert filters[0].operator is eq
    assert len(filters) == 2
    assert post_filters == []


def test_build_search_filters_qualifiers_is_post_filter(
    item_factory: ItemFactory,
) -> None:
    params = {'qualifiers': [item_enums.Qualifier.FIRST_EDITION]}
    filters, post_filters = search_filters.build_search_filters(params)

    assert filters == []
    assert len(post_filters) == 1

    keep = post_filters[0]
    assert keep(item_factory.get(qualifiers=[item_enums.Qualifier.FIRST_EDITION]))
    assert keep(
        item_factory.get(
            qualifiers=[item_enums.Qualifier.FIRST_EDITION, item_enums.Qualifier.REVERSE_HOLO]
        )
    )
    assert not keep(item_factory.get(qualifiers=[]))
    assert not keep(item_factory.get(qualifiers=[item_enums.Qualifier.REVERSE_HOLO]))


def test_build_search_filters_no_qualifiers_adds_post_filter() -> None:
    _, post_filters = search_filters.build_search_filters({'no_qualifiers': True})

    assert len(post_filters) == 1


def test_build_search_filters_no_qualifiers_adds_no_sql_filter() -> None:
    filters, _ = search_filters.build_search_filters({'no_qualifiers': True})

    assert filters == []


def test_build_search_filters_no_qualifiers_false_adds_no_post_filter() -> None:
    _, post_filters = search_filters.build_search_filters({'no_qualifiers': False})

    assert post_filters == []


def test_no_qualifiers_filter_keeps_item_without_qualifiers(item_factory: ItemFactory) -> None:
    keep = search_filters.no_qualifiers_filter()

    assert keep(item_factory.get(qualifiers=[]))


def test_no_qualifiers_filter_drops_item_with_qualifiers(item_factory: ItemFactory) -> None:
    keep = search_filters.no_qualifiers_filter()

    assert not keep(item_factory.get(qualifiers=[item_enums.Qualifier.FIRST_EDITION]))
