import re
from enum import Enum

from .item_enums import Language


class Era(Enum):
    NON_TCG = 'Non-TCG'
    OLD_BACK = '旧裏'
    E_SERIES = 'eSeries'
    ADV_PCG = 'ADV/PCG'
    MIDDLE_ERA = 'Middle Era'
    MODERN = 'Modern'
    FOREIGN = 'FOREIGN'
    GROUP = 'Group'


ERA_SETS = {
    Era.NON_TCG: [
        'Bandai 1996 Green',
        'Bandai 1996 Red',
        'Bandai 1997',
        'Sealdass',
        'Topsun Green',
        'Topsun Blue',
        'Meiji Get Card',
        'Carddass Anime',
        'Battle-e',
    ],
    Era.OLD_BACK: [
        'Base Set',
        'Base Set No Rarity',
        'Jungle',
        'Fossil',
        'Rocket',
        'Gym 1',
        'Gym 2',
        'Nivy City',
        'Hanada City',
        'Kuchiba City',
        'Tamamushi City',
        'Yamabuki City',
        'Guren Town',
        'Southern Islands',
        'Neo 1',
        'Neo 2',
        'Neo 2 Premium File',
        'Neo 3',
        'Neo 3 Premium File',
        'Neo 4',
        'Coro Coro Promo',
        'Vending',
        'WHF Promo',
        'Masaki Promo',
        'GB Promo',
        'Natta Wake Promo',
        'CD Promo',
        'Asobikata Promo',
        'Red/Green Gift Set',
        'Bulbasaur Intro Pack',
        'Squirtle Intro Pack',
        'Chikorita Deck',
        'Totodile Deck',
    ],
    Era.E_SERIES: [
        'Expedition Base Set',
        'The Town On No Map',
        'Wind From The Sea',
        'Split Earth',
        'Mysterious Mountains',
        'JR Rally Promo',
        'Pokemon e Starter Deck',
        'Pokemon VS',
        'Web Series',
        "McDonald's Promo",
        "Trainer's Magazine Promo",
        'Battle Road Promo',
        'Space World Promo',
    ],
    Era.ADV_PCG: [
        'ADV Expansion Pack',
        'Miracle Of The Desert',
        'Rulers Of The Heavens',
        'Magma vs Aqua',
        'Undone Seal',
        'Flight Of Legends',
        'Clash Of The Blue Sky',
        'Rocket Gang Strikes Back',
        'Silver Deck Kit',
        'Golden Sky, Silvery Ocean',
        'Mirage Forest',
        'Holon Research Tower',
        'Holon Research Tower Lightning Deck',
        'Holon Research Tower Fire Deck',
        'Holon Phantom',
        'Miracle Crystal',
        'Offense And Defense Of The Furthest Ends',
        'World Champions Pack',
        'Play Promo',
        'Meiji Promo',
        '711 Promo',
        'PCG Promo',
        'SBR Lottery Promo',
        'Feraligatr Starter Deck',
        'Fire Quick Construction Pack',
        'Lucario Quarter Deck',
        'Treecko Constructed Deck',
    ],
    Era.MIDDLE_ERA: [
        'Space-Time Creation',
        'Secret of the Lakes',
        'Shining Darkness',
        'Moonlit Pursuit',
        'Dawn Dash',
        'Cry From The Mysterious',
        'Temple Of Anger',
        'Intense Fight In The Destroyed Sky',
        "Galactic's Conquest",
        'Bonds To The End Of Time',
        'Beat Of The Frontier',
        'Advent Of Arceus',
        'DP Promo',
        'Heart Gold',
        'Soul Silver',
        'Reviving Legends',
        'Clash At The Summit',
        'Tyranitar Constructed Deck',
        'LP Promo',
        '10th Anniversary Promo',
        'DP Card Exchange Promo',
        'XY Promo',
        'Movie Commemoration Pack',
        'Theater Limited VS',
    ],
    Era.MODERN: [
        'GX Ultra Shiny',
        'Classic Collection',
        'Mega Starter Set Gengar',
    ],
    Era.GROUP: [
        'Group',
    ],
}

# e.g. 'sv9', 'sv2a', 'm1L' or 'mC'
MODERN_SET_CODE = re.compile(r'(s|sv|sm|m)([0-9]+[a-zA-Z]?|[A-Z])')

_ERA_BY_SET = {set_name: era for era, set_names in ERA_SETS.items() for set_name in set_names}


def era_for_set(set_name: str, language: Language) -> Era | None:
    """The era a set belongs to, or None if it hasn't been assigned one"""
    if language != Language.JAPANESE:
        return Era.FOREIGN
    if MODERN_SET_CODE.fullmatch(set_name):
        return Era.MODERN
    return _ERA_BY_SET.get(set_name)
