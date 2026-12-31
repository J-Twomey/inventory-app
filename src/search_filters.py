from typing import Any

from sqlalchemy import func, select
from sqlalchemy.sql.elements import ColumnElement

from .database import Base
from .item_enums import Qualifier
from .models import (
    GradingRecord,
    Item,
    Submission,
)

SearchModels = tuple[type[Base], ...]

ITEM_SEARCH_MODELS: SearchModels = (Item,)
GRADING_RECORD_SEARCH_MODELS: SearchModels = (GradingRecord, Submission, Item)


# qualifiers is stored as a JSON array of enum values, e.g. '[0, 2]'
def has_qualifier_filter(qualifier: Qualifier) -> ColumnElement[bool]:
    entries = func.json_each(Item.qualifiers).table_valued('value')
    return select(entries.c.value).where(entries.c.value == qualifier.value).exists()


def no_qualifiers_filter() -> ColumnElement[bool]:
    return func.json_array_length(Item.qualifiers) == 0


def in_submission_filter(submission_number: int) -> ColumnElement[bool]:
    return Item.submissions.any(GradingRecord.submission_number == submission_number)


def search_column(models: SearchModels, field: str) -> Any:  # noqa: ANN401
    for model in models:
        if hasattr(model, field):
            return getattr(model, field)
    raise AttributeError(f'No searchable column named {field}')


def build_search_filters(
    search_params: dict[str, Any],
    models: SearchModels = ITEM_SEARCH_MODELS,
) -> list[ColumnElement[bool]]:
    filters: list[ColumnElement[bool]] = []
    for field, value in search_params.items():
        if value is None or value == []:
            continue

        if field == 'no_qualifiers':
            if value:
                filters.append(no_qualifiers_filter())
        elif field == 'qualifiers':
            filters.extend(has_qualifier_filter(q) for q in value)
        elif field == 'in_submission':
            filters.append(in_submission_filter(value))
        elif field.endswith('_min'):
            base_field = field.removesuffix('_min')
            column = search_column(models, base_field)
            filters.append(column >= value)
        elif field.endswith('_max'):
            base_field = field.removesuffix('_max')
            column = search_column(models, base_field)
            filters.append(column <= value)
        elif isinstance(value, str):
            column = search_column(models, field)
            filters.append(func.lower(column) == value.lower())
        else:
            column = search_column(models, field)
            filters.append(column == value)
    return filters
