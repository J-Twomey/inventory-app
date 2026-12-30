from collections import Counter

import pytest

from src.eras import ERA_SETS, Era, era_for_set
from src.item_enums import Language


@pytest.mark.parametrize(
    ('set_name', 'expected'),
    [
        pytest.param('Base Set', Era.OLD_BACK, id='listed_set'),
        pytest.param('Group', Era.GROUP, id='group_purchase'),
        pytest.param('s8', Era.MODERN, id='s_code'),
        pytest.param('sv10', Era.MODERN, id='sv_code'),
        pytest.param('sm10', Era.MODERN, id='sm_code'),
        pytest.param('m2', Era.MODERN, id='m_code'),
        pytest.param('sv2a', Era.MODERN, id='code_with_lowercase_suffix'),
        pytest.param('m1L', Era.MODERN, id='code_with_uppercase_suffix'),
        pytest.param('mC', Era.MODERN, id='code_without_number'),
        pytest.param('zz1', None, id='unknown_code'),
        pytest.param('Not A Set', None, id='unlisted_set'),
    ],
)
def test_era_for_japanese_set(set_name: str, expected: Era | None) -> None:
    assert era_for_set(set_name, Language.JAPANESE) == expected


@pytest.mark.parametrize(
    'set_name',
    [
        pytest.param('Base Set', id='listed_set'),
        pytest.param('sv10', id='modern_code'),
        pytest.param('Not A Set', id='unlisted_set'),
    ],
)
def test_era_for_non_japanese_set_is_foreign(set_name: str) -> None:
    assert era_for_set(set_name, Language.ENGLISH) == Era.FOREIGN


def test_each_set_is_listed_once() -> None:
    counts = Counter(name for set_names in ERA_SETS.values() for name in set_names)
    assert [name for name, count in counts.items() if count > 1] == []
