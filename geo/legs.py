"""Aktiven Reiseabschnitt bestimmen (von fetch.py und build.py per Pfad geladen)."""
import datetime as dt, json, os
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Europe/Stockholm')
GEO = os.path.dirname(os.path.abspath(__file__))
SUFFIX = {'north': '', 'south': '_south'}


def load_cfg():
    return json.load(open(os.path.join(GEO, 'config.json')))


def route_file(route, base):
    """route_file('south', 'pts') -> geo/pts_south.json"""
    return os.path.join(GEO, base + SUFFIX[route] + '.json')


def active(now=None, cfg=None):
    """Gibt (leg, start) zurück. start = naive Ortszeit (datetime) für die Durchfahrtsrechnung."""
    cfg = cfg or load_cfg()
    now = (now or dt.datetime.now(TZ)).astimezone(TZ).replace(tzinfo=None)
    legs = cfg['legs']
    leg = next((l for l in legs if dt.datetime.fromisoformat(l['until']) >= now), legs[-1])
    leg = dict(leg)
    nxt_hour = (now + dt.timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
    if leg.get('mode') == 'stay':
        nx = next((l for l in legs if l['id'] == leg.get('next')), None)
        dep = dt.datetime.fromisoformat(nx['depart']) if nx and nx.get('depart') else None
        if dep and dep - now <= dt.timedelta(hours=cfg.get('previewH', 72)):
            start, leg['preview'] = dep, True
        else:
            start, leg['preview'] = nxt_hour, False
        leg['nextTitle'] = nx['title'] if nx else ''
        if nx and 'charge' in nx:
            leg['charge'] = nx['charge']
        for key in ('startAt', 'endAt', 'from', 'to'):  # Teilstrecke der nächsten Fahrt übernehmen
            if nx and nx.get(key):
                leg[key] = nx[key]
        leg['nextDepart'] = nx.get('depart') if nx else None
    else:
        start = dt.datetime.fromisoformat(leg['depart'])
        if start < now - dt.timedelta(hours=20):  # Abfahrt lange vorbei -> ab jetzt rechnen
            start = nxt_hour
    return leg, start
