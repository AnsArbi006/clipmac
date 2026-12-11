"""Channel workflows. Dashboard selection never changes another channel's rules."""
from __future__ import annotations

import json
import re
import string
import threading
from copy import deepcopy

from . import accounts
from .state import RUNTIME, atomic_json, settings

_LOCK = threading.RLock()
FIELDS = {
    'enabled', 'streamers', 'lookback_hours', 'top_per_streamer', 'selection_scope',
    'publish_enabled', 'publish_interval_minutes', 'publish_batch_size',
    'publish_batch_interval_minutes', 'poll_minutes', 'facecam', 'facecam_share',
    'require_split_facecam', 'description_template', 'made_for_kids', 'content_type',
    'auto_expand_lookback', 'max_lookback_hours', 'daily_publish_limit',
    'streamer_daily_limits', 'streamer_languages',
    'automatic_quality', 'daily_publish_exception',
}
PROFILE_DEFAULTS = {'auto_expand_lookback': False, 'max_lookback_hours': 720, 'daily_publish_limit': 10,
                    'streamer_daily_limits': {}, 'streamer_languages': {},
                    'automatic_quality': False, 'daily_publish_exception': {}}


def _read():
    path = RUNTIME / 'channel_profiles.json'
    data = json.loads(path.read_text()) if path.exists() else {'version': 1, 'profiles': {}}
    if data.get('version') != 1 or not isinstance(data.get('profiles'), dict):
        raise RuntimeError('Kanalprofile sind ungültig. Bitte die lokale Sicherung prüfen.')
    return data


def _seed():
    """Migrate existing behavior once; subsequently added channels start disabled."""
    data = _read()
    cfg = settings()
    available = accounts.snapshot()
    changed = False
    for account in available['items']:
        channel_id = account['id']
        if channel_id in data['profiles']:
            for key, value in PROFILE_DEFAULTS.items():
                if key not in data['profiles'][channel_id]:
                    data['profiles'][channel_id][key] = deepcopy(value)
                    changed = True
            continue
        initial = not data['profiles'] and channel_id == cfg.get('channel_id')
        value = {**deepcopy(PROFILE_DEFAULTS), **{key: deepcopy(cfg[key]) for key in FIELDS if key in cfg}}
        value.update(channel_id=channel_id, enabled=initial, description_template='',
                     made_for_kids=False, content_type='clips')
        if not initial:
            value['daily_publish_exception'] = {}
            value['streamers'] = []
            value['streamer_daily_limits'] = {}
            value['streamer_languages'] = {}
        data['profiles'][channel_id] = value
        changed = True
    if changed:
        atomic_json(RUNTIME / 'channel_profiles.json', data, private=True)
    return data, available


def list_profiles():
    with _LOCK:
        data, available = _seed()
        result = []
        for account in available['items']:
            value = deepcopy(data['profiles'][account['id']])
            value.update(channel_title=account['title'], connected=account['connected'])
            result.append(value)
        return result


def _validate(changes):
    if not isinstance(changes, dict) or not changes.keys() <= FIELDS:
        raise ValueError('Unbekanntes Profilfeld.')
    result = deepcopy(changes)
    for key in {'enabled', 'publish_enabled', 'facecam', 'require_split_facecam', 'made_for_kids', 'auto_expand_lookback', 'automatic_quality'} & changes.keys():
        if type(changes[key]) is not bool:
            raise ValueError(f'{key}: Bitte Ja oder Nein auswählen.')
    for key, low, high in [('lookback_hours',1,720), ('max_lookback_hours',1,720), ('top_per_streamer',1,20),
                         ('publish_interval_minutes',0,1440), ('publish_batch_size',1,20),
                         ('publish_batch_interval_minutes',1,1440), ('poll_minutes',1,1440),
                         ('daily_publish_limit',1,100)]:
        if key in changes and (type(changes[key]) is not int or not low <= changes[key] <= high):
            raise ValueError(f'{key}: Ganze Zahl zwischen {low} und {high} erforderlich.')
    if 'streamers' in changes:
        names = changes['streamers']
        if not isinstance(names, list) or len(names) > 30 or any(not isinstance(n,str) for n in names):
            raise ValueError('Bitte höchstens 30 Twitch-Namen als Liste angeben.')
        result['streamers'] = list(dict.fromkeys(n.strip().lower() for n in names))
        if any(not re.fullmatch(r'[a-z0-9_]{3,25}',n) for n in result['streamers']):
            raise ValueError('Ungültiger Twitch-Kanalname.')
    if 'daily_publish_exception' in changes and changes['daily_publish_exception'] != {}:
        from .daily_limit import active_exception
        value=changes['daily_publish_exception']
        if not isinstance(value,dict) or not active_exception({'daily_publish_exception':value},value.get('date'))[0]:
            raise ValueError('Tagesausnahme braucht ein gültiges Datum YYYY-MM-DD und 1–10 zusätzliche Plätze.')
    if 'selection_scope' in changes and changes['selection_scope'] not in {'global','per_streamer'}:
        raise ValueError('Ungültige Clip-Auswahl.')
    for field in ('streamer_daily_limits', 'streamer_languages'):
        if field not in changes:
            continue
        mapping = changes[field]
        if (not isinstance(mapping, dict) or len(mapping) > 30
                or any(not isinstance(k, str) or not re.fullmatch(r'[a-z0-9_]{3,25}', k) for k in mapping)):
            raise ValueError(f'{field}: Bitte gültige Twitch-Logins als Schlüssel verwenden.')
        if field == 'streamer_daily_limits':
            if any(type(v) is not int or not 1 <= v <= 100 for v in mapping.values()):
                raise ValueError('Tagesanteile müssen ganze Zahlen zwischen 1 und 100 sein.')
        elif any(v not in ('de', 'en') for v in mapping.values()):
            raise ValueError('Streamer-Sprachen müssen de oder en sein.')
    if 'content_type' in changes and changes['content_type'] not in {'clips','kids','black_stories'}:
        raise ValueError('Unbekannte Kanalart.')
    if 'facecam_share' in changes and (type(changes['facecam_share']) not in (int,float) or changes['facecam_share'] not in (1/3,0.5)):
        raise ValueError('Facecam-Anteil muss ein Drittel oder die Hälfte sein.')
    if 'description_template' in changes:
        template = changes['description_template']
        if not isinstance(template,str) or len(template)>4900:
            raise ValueError('Beschreibungsvorlage darf höchstens 4900 Zeichen enthalten.')
        try:
            for _,name,spec,conversion in string.Formatter().parse(template):
                if name is not None and (name not in {'title','streamer','hashtags'} or spec or conversion):
                    raise ValueError('Nur {title}, {streamer} und {hashtags} sind als Platzhalter erlaubt.')
        except ValueError:
            raise ValueError('Ungültige Beschreibungsvorlage. Erlaubt: {title}, {streamer}, {hashtags}.')
    return result


def save(channel_id, changes):
    changes = _validate(changes)
    with _LOCK:
        data, available = _seed()
        if channel_id not in {a['id'] for a in available['items']}:
            raise ValueError('Diesen YouTube-Kanal bitte zuerst verbinden.')
        value = {**data['profiles'][channel_id], **changes}
        limits = value.get('streamer_daily_limits') or {}
        if limits and set(limits) != set(value.get('streamers', [])):
            raise ValueError('Für die feste Aufteilung muss jeder ausgewählte Streamer einen Tagesanteil haben. Bitte Streamer und Tagesanteile gemeinsam ändern.')
        if (value.get('auto_expand_lookback') is True and value.get('content_type', 'clips') == 'clips'
                and value['max_lookback_hours'] < value['lookback_hours']):
            raise ValueError('Das maximale Suchalter muss mindestens so groß wie das Startfenster sein.')
        data['profiles'][channel_id] = value
        atomic_json(RUNTIME / 'channel_profiles.json', data, private=True)
    return next(p for p in list_profiles() if p['channel_id'] == channel_id)


def config_for(channel_id):
    """Return effective rules even if disabled; callers must respect enabled."""
    profile = next((p for p in list_profiles() if p['channel_id'] == channel_id), None)
    return {**settings(), **profile} if profile else None


def configs():
    base = settings()
    return [{**base, **p} for p in list_profiles() if p.get('enabled') and p.get('connected')]


def apply_metadata(result, cfg, clip):
    result = deepcopy(result)
    metadata = result.setdefault('metadata', {})
    metadata['made_for_kids'] = bool(cfg.get('made_for_kids', False))
    template = cfg.get('description_template', '')
    if template:
        hashtags = ' '.join(re.findall(r'#[\w]+', metadata.get('description','')))
        metadata['description'] = template.format(title=metadata.get('title',''),
            streamer=clip.get('broadcaster_name',''), hashtags=hashtags)[:4900]
    return result


def sync_selected(cfg):
    """Keep the legacy settings editor scoped to the selected channel only."""
    channel_id = cfg.get('channel_id')
    if channel_id and any(p['channel_id'] == channel_id for p in list_profiles()):
        return save(channel_id, {k: deepcopy(v) for k,v in cfg.items() if k in FIELDS and k != 'enabled'})
    return None
