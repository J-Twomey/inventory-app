import re
import unicodedata
from functools import cache
from pathlib import Path

SPRITE_DIR = Path('static/img/sprites')

type SpriteIndex = dict[str, list[tuple[tuple[str, ...], str]]]


def tokenize(text: str) -> tuple[str, ...]:
    text = text.replace('♀', ' f ').replace('♂', ' m ')
    text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode().lower()
    # Apostrophes and periods are dropped rather than split on, so "Farfetch'd" becomes
    # farfetchd and "Mr. Mime" becomes mr mime, matching the sprite filenames
    text = re.sub(r"['.]", '', text)
    return tuple(re.findall(r'[a-z0-9]+', text))


@cache
def sprite_index() -> SpriteIndex:
    index: SpriteIndex = {}
    for path in SPRITE_DIR.glob('*.png'):
        key = tuple(path.stem.split('-'))
        index.setdefault(key[0], []).append((key, path.stem))
    # Longest first so "Porygon-Z" matches porygon-z rather than porygon
    for candidates in index.values():
        candidates.sort(key=lambda c: len(c[0]), reverse=True)
    return index


def find_pokemon(name: str | None) -> str | None:
    if not name:
        return None
    tokens = tokenize(name)
    index = sprite_index()
    found: set[str] = set()
    i = 0
    while i < len(tokens):
        for key, identifier in index.get(tokens[i], []):
            if tokens[i : i + len(key)] == key:
                found.add(identifier)
                i += len(key)
                break
        else:
            i += 1
    return found.pop() if len(found) == 1 else None
