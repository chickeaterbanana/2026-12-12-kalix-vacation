#!/usr/bin/env python3
"""Holt alle Quellen per curl und legt die Rohdaten im Repo ab.

Aufruf: python3 -I geo/fetch.py            (aus dem Repo-Wurzelordner)
Ergebnis:
  data/raw/YYYY-MM-DD/HHMM/warnings.json      SMHI-Warnungen (Original)
  data/raw/YYYY-MM-DD/HHMM/vagkollen.html.gz  vagkollen.se/vaglag/e4 (Original)
  data/raw/YYYY-MM-DD/HHMM/weather.json.gz    SMHI-Punktprognosen je Routenpunkt (Original)
  work/in_*.json                              Eingaben für build.py
Schlägt eine Quelle fehl, wird FEHLER <quelle> ausgegeben und build.py nimmt den
letzten Stand aus data/history.json.
"""
import datetime as dt, gzip, json, os, subprocess, sys, time
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TZ = ZoneInfo('Europe/Stockholm')
NOW = dt.datetime.now(TZ)
RAW = os.path.join(ROOT, 'data', 'raw', NOW.strftime('%Y-%m-%d'), NOW.strftime('%H%M'))
WORK = os.path.join(ROOT, 'work')
os.makedirs(RAW, exist_ok=True)
os.makedirs(WORK, exist_ok=True)

WARN_URL = 'https://opendata-download-warnings.smhi.se/ibww/api/version/1/warning.json'
WX_URL = 'https://opendata-download-metfcst.smhi.se/api/category/snow1g/version/1/geotype/point/lon/{lon}/lat/{lat}/data.json'
VAG_URL = 'https://vagkollen.se/vaglag/e4'

import importlib.util
_spec = importlib.util.spec_from_file_location('legs', os.path.join(ROOT, 'geo', 'legs.py'))
LEGS = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(LEGS)
LEG, _START = LEGS.active(NOW)
ROUTE = LEG['route']
print('Abschnitt:', LEG['id'], '| Route:', ROUTE)


def curl(url, tries=3):
    last = b''
    for i in range(tries):
        r = subprocess.run(['curl', '-sS', '-m', '40', '-A', 'Mozilla/5.0', url], capture_output=True)
        if r.returncode == 0 and r.stdout:
            return r.stdout
        last = r.stderr
        time.sleep(4 * (i + 1))
    raise RuntimeError(last.decode('utf-8', 'replace')[:200])


ok = {}
# SMHI-Warnungen
try:
    b = curl(WARN_URL)
    if not isinstance(json.loads(b), list):
        raise RuntimeError('unerwartetes JSON (keine Liste)')
    open(os.path.join(RAW, 'warnings.json'), 'wb').write(b)
    open(os.path.join(WORK, 'in_warnings.json'), 'wb').write(b)
    ok['warnings'] = True
except Exception as e:
    print('FEHLER SMHI-Warnungen:', e)

# vagkollen
try:
    b = curl(VAG_URL)
    if b'vx-txt' not in b:
        raise RuntimeError('unerwartetes HTML (keine Abschnitte)')
    with gzip.open(os.path.join(RAW, 'vagkollen.html.gz'), 'wb') as f:
        f.write(b)
    open(os.path.join(WORK, 'in_vagkollen.html'), 'wb').write(b)
    ok['vagkollen'] = True
except Exception as e:
    print('FEHLER vagkollen:', e)

# SMHI-Punktprognosen
try:
    pts = json.load(open(LEGS.route_file(ROUTE, 'pts')))
    out, miss = [], []
    for lat, lon, km in pts:
        try:
            d = json.loads(curl(WX_URL.format(lat=lat, lon=lon)))
            if len(d.get('timeSeries') or []) < 2:
                raise RuntimeError('leere Zeitreihe')
        except Exception as e:  # z. B. Punkt außerhalb des SMHI-Gebiets (DK/DE)
            miss.append(km); continue
        out.append({'lat': lat, 'lon': lon, 'km': km, 'data': d})
    if miss:
        print('HINWEIS SMHI: keine Prognose für km', miss)
    if len(out) < len(pts) / 2:
        raise RuntimeError(f'nur {len(out)} von {len(pts)} Punkten')
    with gzip.open(os.path.join(RAW, 'weather.json.gz'), 'wt', encoding='utf-8') as f:
        json.dump(out, f, separators=(',', ':'))
    json.dump(out, open(os.path.join(WORK, 'in_weather.json'), 'w'), separators=(',', ':'))
    ok['weather'] = True
except Exception as e:
    print('FEHLER SMHI-Prognose:', e)

json.dump({'time': NOW.isoformat(timespec='minutes'), 'leg': LEG['id'], 'route': ROUTE, 'raw': os.path.relpath(RAW, ROOT), 'ok': ok},
          open(os.path.join(WORK, 'fetch_status.json'), 'w'))
print('Rohdaten:', os.path.relpath(RAW, ROOT), '| ok:', ', '.join(ok) or 'nichts')
sys.exit(0 if ok else 1)
