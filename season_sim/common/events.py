from __future__ import annotations

from typing import Dict, Iterable, List, Sequence

EVENT_NAME_TO_SLUG: Dict[str, str] = {
    "Australian Grand Prix": "Australian_Grand_Prix",
    "Chinese Grand Prix": "Chinese_Grand_Prix",
    "Japanese Grand Prix": "Japanese_Grand_Prix",
    "Bahrain Grand Prix": "Bahrain_Grand_Prix",
    "Saudi Arabian Grand Prix": "Saudi_Arabian_Grand_Prix",
    "Miami Grand Prix": "Miami_Grand_Prix",
    "Emilia Romagna Grand Prix": "Emilia_Romagna_Grand_Prix",
    "Monaco Grand Prix": "Monaco_Grand_Prix",
    "Spanish Grand Prix": "Spanish_Grand_Prix",
    "Canadian Grand Prix": "Canadian_Grand_Prix",
    "Austrian Grand Prix": "Austrian_Grand_Prix",
    "British Grand Prix": "British_Grand_Prix",
    "Belgian Grand Prix": "Belgian_Grand_Prix",
    "Hungarian Grand Prix": "Hungarian_Grand_Prix",
    "Dutch Grand Prix": "Dutch_Grand_Prix",
    "Italian Grand Prix": "Italian_Grand_Prix",
    "Azerbaijan Grand Prix": "Azerbaijan_Grand_Prix",
    "Singapore Grand Prix": "Singapore_Grand_Prix",
    "United States Grand Prix": "United_States_Grand_Prix",
    "Mexico City Grand Prix": "Mexico_City_Grand_Prix",
    "Brazilian Grand Prix": "Brazilian_Grand_Prix",
    "Las Vegas Grand Prix": "Las_Vegas_Grand_Prix",
    "Qatar Grand Prix": "Qatar_Grand_Prix",
    "Abu Dhabi Grand Prix": "Abu_Dhabi_Grand_Prix",
}

EVENT_SLUG_TO_NAME: Dict[str, str] = {v: k for k, v in EVENT_NAME_TO_SLUG.items()}

MINI_SEASON_EVENTS: Sequence[str] = (
    "Saudi Arabian Grand Prix",
    "Monaco Grand Prix",
    "United States Grand Prix",
)

MINI_SEASON_SLUGS: Sequence[str] = tuple(EVENT_NAME_TO_SLUG[e] for e in MINI_SEASON_EVENTS)


def canonical_event_name(event: str) -> str:
    if event in EVENT_NAME_TO_SLUG:
        return event
    if event in EVENT_SLUG_TO_NAME:
        return EVENT_SLUG_TO_NAME[event]

    spaced = event.replace("_", " ").strip()
    if spaced in EVENT_NAME_TO_SLUG:
        return spaced

    underscored = event.replace(" ", "_").strip()
    if underscored in EVENT_SLUG_TO_NAME:
        return EVENT_SLUG_TO_NAME[underscored]

    return spaced


def canonical_event_slug(event: str) -> str:
    name = canonical_event_name(event)
    if name in EVENT_NAME_TO_SLUG:
        return EVENT_NAME_TO_SLUG[name]
    return name.replace(" ", "_")


def normalize_events(events: Iterable[str] | None, default_mini: bool = False) -> List[str]:
    if events:
        return [canonical_event_name(e) for e in events]
    if default_mini:
        return list(MINI_SEASON_EVENTS)
    return []


def sort_event_slugs_for_viewer(slugs: Iterable[str]) -> List[str]:
    order = {slug: i for i, slug in enumerate(MINI_SEASON_SLUGS)}
    return sorted(set(slugs), key=lambda s: (order.get(s, 9999), s))
