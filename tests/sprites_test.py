import pytest

from src.sprites import find_pokemon, tokenize


@pytest.mark.parametrize(
    ('text', 'expected'),
    [
        pytest.param('Dark Charizard', ('dark', 'charizard'), id='lowercases_and_splits'),
        pytest.param("Farfetch'd", ('farfetchd',), id='drops_apostrophe'),
        pytest.param('Farfetch\u2019d', ('farfetchd',), id='drops_curly_apostrophe'),
        pytest.param('Mr. Mime', ('mr', 'mime'), id='drops_period'),
        pytest.param('Ho-Oh', ('ho', 'oh'), id='splits_on_hyphen'),
        pytest.param('Flabébé', ('flabebe',), id='strips_accents'),
        pytest.param('Nidoran♀', ('nidoran', 'f'), id='female_symbol'),
        pytest.param('Nidoran♂', ('nidoran', 'm'), id='male_symbol'),
        pytest.param('Type: Null', ('type', 'null'), id='splits_on_colon'),
    ],
)
def test_tokenize(text: str, expected: tuple[str, ...]) -> None:
    assert tokenize(text) == expected


@pytest.mark.parametrize(
    ('name', 'expected'),
    [
        pytest.param('Delibird', 'delibird', id='exact_name'),
        pytest.param('Holiday DELIBIRD Promo', 'delibird', id='within_name_any_case'),
        pytest.param('Dark Charizard', 'charizard', id='dark_prefix'),
        pytest.param('Light Dragonite', 'dragonite', id='light_prefix'),
        pytest.param("Blaine's Moltres", 'moltres', id='trainer_owned'),
        pytest.param('Alolan Vulpix', 'vulpix', id='regional_form_uses_base'),
        pytest.param('Mewtwo ex', 'mewtwo', id='does_not_match_mew_inside_mewtwo'),
        pytest.param('Porygon-Z', 'porygon-z', id='prefers_longest_match'),
        pytest.param('Mr Mime', 'mr-mime', id='multi_word_name'),
        pytest.param("Farfetch'd", 'farfetchd', id='apostrophe_in_name'),
        pytest.param('Nidoran (f)', 'nidoran-f', id='nidoran_f'),
        pytest.param('Tapu Koko GX', 'tapu-koko', id='multi_word_name_with_suffix'),
        pytest.param('Pikachu x2 (Base), Pikachu (Jungle)', 'pikachu', id='same_pokemon_twice'),
        pytest.param('Pikachu, Raichu', None, id='multiple_pokemon'),
        pytest.param('Pikachu & Zekrom GX', None, id='tag_team'),
        pytest.param('Booster Box', None, id='not_a_pokemon'),
        pytest.param('Tapu Booster', None, id='partial_multi_word_name'),
        pytest.param('', None, id='empty'),
        pytest.param(None, None, id='none'),
    ],
)
def test_find_pokemon(name: str | None, expected: str | None) -> None:
    assert find_pokemon(name) == expected
