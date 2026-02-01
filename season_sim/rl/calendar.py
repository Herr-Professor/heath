import json
from pathlib import Path
from typing import List


def _load_openf1_race_sessions(path: Path):
    data = json.loads(path.read_text())
    sessions = data.get('sessions', [])
    races = [s for s in sessions if s.get('session_name') == 'Race' or s.get('session_type') == 'Race']
    races.sort(key=lambda x: x.get('date_start', ''))
    return races


def _event_name_map(location: str, country: str) -> str:
    loc = (location or '').lower()
    ctry = (country or '').lower()

    location_map = {
        'melbourne': 'Australian Grand Prix',
        'sakhir': 'Bahrain Grand Prix',
        'jeddah': 'Saudi Arabian Grand Prix',
        'shanghai': 'Chinese Grand Prix',
        'suzuka': 'Japanese Grand Prix',
        'miami': 'Miami Grand Prix',
        'imola': 'Emilia Romagna Grand Prix',
        'monaco': 'Monaco Grand Prix',
        'montreal': 'Canadian Grand Prix',
        'barcelona': 'Spanish Grand Prix',
        'spielberg': 'Austrian Grand Prix',
        'silverstone': 'British Grand Prix',
        'budapest': 'Hungarian Grand Prix',
        'spa': 'Belgian Grand Prix',
        'zandvoort': 'Dutch Grand Prix',
        'monza': 'Italian Grand Prix',
        'baku': 'Azerbaijan Grand Prix',
        'singapore': 'Singapore Grand Prix',
        'austin': 'United States Grand Prix',
        'mexico city': 'Mexico City Grand Prix',
        'sao paulo': 'Sao Paulo Grand Prix',
        'las vegas': 'Las Vegas Grand Prix',
        'lusail': 'Qatar Grand Prix',
        'yas marina': 'Abu Dhabi Grand Prix',
    }
    for key, name in location_map.items():
        if key in loc:
            return name

    country_map = {
        'australia': 'Australian Grand Prix',
        'bahrain': 'Bahrain Grand Prix',
        'saudi arabia': 'Saudi Arabian Grand Prix',
        'china': 'Chinese Grand Prix',
        'japan': 'Japanese Grand Prix',
        'italy': 'Italian Grand Prix',
        'monaco': 'Monaco Grand Prix',
        'canada': 'Canadian Grand Prix',
        'spain': 'Spanish Grand Prix',
        'austria': 'Austrian Grand Prix',
        'united kingdom': 'British Grand Prix',
        'hungary': 'Hungarian Grand Prix',
        'belgium': 'Belgian Grand Prix',
        'netherlands': 'Dutch Grand Prix',
        'azerbaijan': 'Azerbaijan Grand Prix',
        'singapore': 'Singapore Grand Prix',
        'united states': 'United States Grand Prix',
        'mexico': 'Mexico City Grand Prix',
        'brazil': 'Sao Paulo Grand Prix',
        'qatar': 'Qatar Grand Prix',
        'united arab emirates': 'Abu Dhabi Grand Prix',
    }
    for key, name in country_map.items():
        if key in ctry:
            return name

    return ''


def get_season_event_order(cache_root: Path) -> List[str]:
    openf1_path = cache_root / 'openf1_2025_coverage.json'
    ti_path = cache_root / 'tracinginsights_2025_coverage.json'

    events = []
    if ti_path.exists():
        data = json.loads(ti_path.read_text())
        events = [e['name'] for e in data.get('events', [])]

    if not openf1_path.exists():
        return sorted(events)

    races = _load_openf1_race_sessions(openf1_path)
    order = []
    for r in races:
        name = _event_name_map(r.get('location') or '', r.get('country_name') or '')
        if name and name in events and name not in order:
            order.append(name)

    for e in sorted(events):
        if e not in order:
            order.append(e)

    return order
