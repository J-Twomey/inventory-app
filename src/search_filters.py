from typing import Any

from sqlalchemy import func, select
from sqlalchemy.sql.elements import ColumnElement

from .item_enums import Qualifier
from .models import Item


# qualifiers is stored as a JSON array of enum values, e.g. '[0, 2]'
def has_qualifier_filter(qualifier: Qualifier) -> ColumnElement[bool]:
    entries = func.json_each(Item.qualifiers).table_valued('value')
    return select(entries.c.value).where(entries.c.value == qualifier.value).exists()


def no_qualifiers_filter() -> ColumnElement[bool]:
    return func.json_array_length(Item.qualifiers) == 0


def build_search_filters(search_params: dict[str, Any]) -> list[ColumnElement[bool]]:
    filters: list[ColumnElement[bool]] = []
    for field, value in search_params.items():
        if value is None or value == []:
            continue

        if field == 'no_qualifiers':
            if value:
                filters.append(no_qualifiers_filter())
        elif field == 'qualifiers':
            filters.extend(has_qualifier_filter(q) for q in value)
        elif field.endswith('_min'):
            base_field = field.removesuffix('_min')
            column = getattr(Item, base_field)
            filters.append(column >= value)
        elif field.endswith('_max'):
            base_field = field.removesuffix('_max')
            column = getattr(Item, base_field)
            filters.append(column <= value)
        elif isinstance(value, str):
            column = getattr(Item, field)
            filters.append(func.lower(column) == value.lower())
        else:
            column = getattr(Item, field)
            filters.append(column == value)
    return filters
