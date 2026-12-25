#!/usr/bin/env python3
"""Baut aus work/in_* einen neuen Stand, hängt ihn an data/history.json an,
dünnt die Historie aus und schreibt out/index.html.

Aufruf (aus dem Repo-Wurzelordner): python3 -I geo/build.py [--no-append]

Ausdünnung (Wunsch Bjarne): Stände der letzten 48 h bleiben stündlich,
ältere nur einer je 8-h-Block (00–08, 08–16, 16–24 Uhr schwedische Zeit).
Dasselbe gilt für die Rohdaten-Ordner unter data/raw/.

Ausgaben auf stdout:
  UNÜBERSETZT <id>   Warnung ohne deutschen Text -> geo/translations.json ergänzen, neu bauen (--no-append)
  MELDEN <text>      relevante Änderung gegenüber dem vorherigen Stand
"""
import datetime as dt, html, json, math, os, re, shutil, sys
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
G = lambda *p: os.path.join(ROOT, 'geo', *p)
W = lambda *p: os.path.join(ROOT, 'work', *p)
TZ = ZoneInfo('Europe/Stockholm')
NOW = dt.datetime.now(dt.timezone.utc)
if os.environ.get('KALIX_NOW'):  # nur zum Testen: KALIX_NOW=2026-12-21T10:00 (Ortszeit)
    NOW = dt.datetime.fromisoformat(os.environ['KALIX_NOW']).replace(tzinfo=TZ).astimezone(dt.timezone.utc)
APPEND = '--no-append' not in sys.argv

import importlib.util
_spec = importlib.util.spec_from_file_location('legs', G('legs.py'))
LEGS = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(LEGS)
CFG = LEGS.load_cfg()
LEG, START = LEGS.active(NOW, CFG)
ROUTE = LEG['route']
ST = json.load(open(LEGS.route_file(ROUTE, 'static')))
ST['start'] = START.strftime('%Y-%m-%dT%H:%M')
HIST_P = os.path.join(ROOT, 'data', 'history.json')
hist = json.load(open(HIST_P))
for _s in hist:
    _s.setdefault('route', 'north')
same = [s for s in (hist if APPEND else hist[:-1]) if s['route'] == ROUTE]  # --no-append: eigenen Stand nicht als Vorgänger nehmen
prev = same[-1] if same else None
LINE, LK = ST['line'], ST['lk']

# ---------- Geometrie ----------
def hav(a, b):
    R = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))

def nearest_k(lat, lon):
    best, bi = 1e9, 0
    for i in range(0, len(LINE), 2):
        d = hav((lat, lon), LINE[i])
        if d < best:
            best, bi = d, i
    return LK[bi], best

def in_ring(x, y, ring):
    c = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi:
            c = not c
        j = i
    return c

def in_geom(lat, lon, g):
    polys = g['coordinates'] if g['type'] == 'MultiPolygon' else [g['coordinates']] if g['type'] == 'Polygon' else []
    for p in polys:
        if p and in_ring(lon, lat, p[0]) and not any(in_ring(lon, lat, h) for h in p[1:]):
            return True
    return False

def round_geom(o):
    if isinstance(o, list):
        return [round_geom(x) for x in o]
    if isinstance(o, float):
        return round(o, 4)
    return o

# ---------- Warnungen ----------
LV = {'YELLOW': 'Gelb', 'ORANGE': 'Orange', 'RED': 'Rot'}
TR = json.load(open(G('translations.json')))
untranslated = []

def build_warns():
    try:
        raw = json.load(open(W('in_warnings.json')))
    except Exception:
        return None
    out = []
    for ev in raw:
        for a in ev.get('warningAreas', []):
            lvl = (a.get('warningLevel') or {}).get('code')
            if lvl not in LV:
                continue
            desc = {d['title'].get('code'): d['text'].get('sv', '') for d in a.get('descriptions', [])}
            geom = (a.get('area') or {}).get('geometry')
            t = TR.get(str(a['id']))
            w = {
                'id': a['id'], 'lvl': lvl, 'lvlDe': LV[lvl],
                'ev': t['ev'] if t else ev['event'].get('sv', ''),
                'area': t['area'] if t else a.get('areaName', {}).get('sv', ''),
                'what': t['what'] if t else desc.get('INCIDENT', ''),
                'affect': t['affect'] if t else desc.get('AFFECT', ''),
                'de': bool(t),
                'start': a.get('approximateStart'), 'end': a.get('approximateEnd'),
                'route': False,
                'url': 'https://www.smhi.se/vader/prognoser-och-varningar/varningar-och-meddelanden',
                'geom': round_geom(geom) if geom else None,
            }
            if not t:
                untranslated.append(a['id'])
            sea = '(See)' in w['ev'] or 'hav' in ev['event'].get('sv', '').lower()  # Seewarnungen nie 'auf der Route'
            if geom and not sea:
                ks = [LK[i] for i in range(0, len(LINE), 3) if in_geom(LINE[i][0], LINE[i][1], geom)]
                if ks:
                    w.update(route=True, kFrom=round(min(ks), 2), kTo=round(max(ks), 2))
            out.append(w)
    out.sort(key=lambda w: (not w['route'], -['YELLOW', 'ORANGE', 'RED'].index(w['lvl'])))
    return out

# ---------- vagkollen ----------
KEEP_N = re.compile(r'Stockholm|Arlanda|Knivsta|Uppsala|Björklinge|Hyttön|Gävle|Axmartavlan|Söderhamn|Enånger|Hudiksvall|Gnarp|Sundsvall|Härnösand|Gallsäter|Docksta|Örnsköldsvik|Husum|Umeå|Lövånger|Skellefteå|Jävre|Piteå|Rosvik|Luleå|Töre|Kalix')
DROP_N = re.compile(r'Haparanda|Södertälje|Johanneshov|Hjulsta|flygplats')
KEEP_S = re.compile(r'Södertälje|Nyköping|Norrköping|Linköping|Mjölby|Gränna|Jönköping|Värnamo|Ljungby|Markaryd|Örkelljunga|Helsingborg|Strängnäs|Järna|Ödeshög|Skillingaryd|Hyltebruk|Åstorp|Stockholm')
DROP_S = re.compile(r'^E4\.\d|Haparanda|Umeå|Sundsvall|Gävle|Uppsala|Arlanda|Kalix|Luleå|flygplats|Hjulsta')
KEEP, DROP = (KEEP_S, DROP_S) if ROUTE == 'south' else (KEEP_N, DROP_N)
SECK = json.load(open(LEGS.route_file(ROUTE, 'sections')))
PLACEK = {p['n']: p['k'] for p in ST['places']}

def txt(s):
    return html.unescape(re.sub(r'<[^>]+>', ' ', s)).replace('\xa0', ' ').strip()

def sec_k(name):
    if name in SECK:
        return SECK[name]
    ks = [k for n, k in PLACEK.items() if n in name]
    return [min(ks), max(ks)] if len(ks) >= 2 else None

def build_vag():
    try:
        h = open(W('in_vagkollen.html'), encoding='utf-8').read()
    except Exception:
        return None
    plain = re.sub(r'\s+', ' ', txt(h))
    stamp = re.search(r'\(kl (\d\d:\d\d)\)', plain)
    secs, seen = [], set()
    for m in re.finditer(r'<span class="vx-txt"><b>(.*?)</b><span>(.*?) · sedan ((?:\d{1,2} [a-zåäö]+ kl )?\d\d:\d\d)</span><span class="vx-status"[^>]*>(.*?)</span>', h):
        name, cond, since, status = txt(m.group(1)), txt(m.group(2)), m.group(3), txt(m.group(4))
        dm = re.match(r'(\d{1,2}) ([a-zåäö]+) kl (\d\d:\d\d)', since)  # ab Mitternacht mit Datum: '12 dec kl 21:09'
        if dm:
            mon = {'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'maj': 5, 'jun': 6, 'jul': 7, 'aug': 8, 'sep': 9, 'okt': 10, 'nov': 11, 'dec': 12}.get(dm.group(2)[:3])
            since = f'{int(dm.group(1))}.{mon}. {dm.group(3)}' if mon else dm.group(3)
        if not KEEP.search(name) or DROP.search(name) or name in seen:
            continue
        k = sec_k(name)
        if not k:
            print('HINWEIS Abschnitt ohne km:', name)
            continue
        seen.add(name)
        tail = h[m.end(): m.end() + 6000]
        det = re.search(r'<div class="vx-det".*?</dl>', tail, re.S)
        facts = {}
        if det:
            for a, b in re.findall(r'<dt>(.*?)</dt>\s*<dd>(.*?)</dd>', det.group(0), re.S):
                facts[txt(a)] = txt(b)
        act = next((v for kk, v in facts.items() if kk.startswith('Åtgärd')), '')
        warn = next((v for kk, v in facts.items() if kk.startswith('Varning')), '')
        secs.append({'name': name, 'cond': cond, 'since': since, 'status': status, 'act': act, 'warn': warn,
                     'k1': k[0], 'k2': k[1]})
    # Störungen: Next.js-Flight-Daten zusammensetzen
    flight = ''.join(json.loads('"' + s + '"') for s in re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', h))
    inc, seen = [], set()
    for m in re.finditer(r'\{"id":"(e4-[^"]+)","road".*?"point":\[[-\d.]+,[-\d.]+\][^{}]*\}', flight):
        try:
            o = json.loads(m.group(0))
        except Exception:
            continue
        if o['id'] in seen or o.get('tab') != 'dis':
            continue
        seen.add(o['id'])
        lon, lat = o['point']
        k, dist = nearest_k(lat, lon)
        if dist > (3 if ROUTE == 'north' else 8):  # Südroute ist eine Näherung
            continue
        typ, _, text = o['title'].partition(': ')
        inc.append({'type': typ, 'detail': typ, 'text': text or o['title'], 'sub': o.get('sub', ''),
                    'k': round(k, 2), 'lat': lat, 'lon': lon})
    inc.sort(key=lambda i: i['k'])
    return {'stamp': stamp.group(1) if stamp else None, 'secs': secs, 'incidents': inc}

# ---------- Wetter ----------
def wmo(sym):
    if sym in (1, 2): return 0
    if sym in (3, 4, 5, 6): return 3
    if sym == 7: return 45
    if sym in (8, 9, 10, 18, 19, 20): return 61
    if sym in (11, 21): return 95
    if sym in (12, 13, 14, 22, 23, 24): return 66
    if sym in (15, 16, 17): return 85
    if sym in (25, 26, 27): return 73
    return 3

def sun(lat, lon, day):
    n = day.timetuple().tm_yday
    g = 2 * math.pi / 365 * (n - 1)
    decl = 0.006918 - 0.399912*math.cos(g) + 0.070257*math.sin(g) - 0.006758*math.cos(2*g) + 0.000907*math.sin(2*g) - 0.002697*math.cos(3*g) + 0.00148*math.sin(3*g)
    eqt = 229.18 * (0.000075 + 0.001868*math.cos(g) - 0.032077*math.sin(g) - 0.014615*math.cos(2*g) - 0.040849*math.sin(2*g))
    la = math.radians(lat)
    c = (math.cos(math.radians(90.833)) / (math.cos(la)*math.cos(decl))) - math.tan(la)*math.tan(decl)
    if abs(c) > 1:
        return None
    ha = math.degrees(math.acos(c))
    off = dt.datetime.combine(day, dt.time(12), TZ).utcoffset().total_seconds() / 60
    noon = 720 - 4*lon - eqt + off
    f = lambda m: (dt.datetime.combine(day, dt.time()) + dt.timedelta(minutes=m)).strftime('%Y-%m-%dT%H:%M')
    return f(noon - 4*ha), f(noon + 4*ha)

def _num(v):
    return None if v is None or v == 9999 or v == -9 else v

def build_wx():
    """Stündliches Raster aus SMHI snow1g. Ab ~2,5 Tagen liefert SMHI 3-h- und 6-h-Schritte; Niederschlag ist dann
    die Summe über den Schritt davor (geprüft 13.12. gegen spätere Stundenwerte: Verhältnis ≈ 1). Deshalb wird
    der Wert auf die Stunden (a, b] verteilt; Temperatur und Böen werden linear interpoliert."""
    try:
        raw = json.load(open(W('in_weather.json')))
    except Exception:
        return None
    start = dt.datetime.fromisoformat(ST['start'])
    now_l = NOW.astimezone(TZ).replace(tzinfo=None)
    t0 = min(start, now_l).replace(hour=0, minute=0, second=0, microsecond=0)
    end = max(start + dt.timedelta(hours=30), now_l + dt.timedelta(hours=72))
    end = min(end, now_l + dt.timedelta(hours=240))
    hours = int((end - t0).total_seconds() // 3600) + 1
    out = []
    for p in raw:
        try:
            by = {}
            for t in p['data']['timeSeries']:
                loc = dt.datetime.fromisoformat(t['time'].replace('Z', '+00:00')).astimezone(TZ).replace(tzinfo=None)
                by[loc] = t['data']
            ks = sorted(by)
            if len(ks) < 2:
                raise ValueError('zu wenige Zeitschritte')
        except Exception as e:
            print('HINWEIS SMHI-Punkt km', p.get('km'), 'unbrauchbar:', e)
            continue
        T, S, P, Gu, C = [], [], [], [], []
        j = 0
        for h in range(hours):
            t = t0 + dt.timedelta(hours=h)
            while j < len(ks) - 1 and ks[j] < t:
                j += 1
            b = ks[j]  # erster Zeitschritt >= t (oder letzter)
            a = ks[j - 1] if j > 0 else None
            xb = by[b]
            if t > ks[-1] or t < ks[0] or a is None or t == b:  # außerhalb oder genau auf einem Schritt
                xa, f = xb, 0.0
            else:
                xa = by[a]
                f = (b - t).total_seconds() / (b - a).total_seconds()  # Gewicht von a
            def lin(key):
                va, vb = _num(xa.get(key)), _num(xb.get(key))
                if va is None or vb is None:
                    return vb if vb is not None else va
                return va * f + vb * (1 - f)
            step = (b - a).total_seconds() / 3600 if a is not None and ks[0] < t <= ks[-1] else 1.0
            step = max(step, 1.0)
            inside = ks[0] <= t <= ks[-1]
            pr = (_num(xb.get('precipitation_amount_mean')) or 0.0) / step if inside else 0.0
            fz = (_num(xb.get('precipitation_frozen_part')) or 0) / 100
            fz = min(max(fz, 0), 1)
            tt = lin('air_temperature')
            T.append(round(tt, 1) if tt is not None else (T[-1] if T else 0.0))
            P.append(round(pr, 2))
            S.append(round(pr * fz, 2))
            Gu.append(round((lin('wind_speed_of_gust') or 0) * 3.6, 1))
            C.append(wmo(_num(xb.get('symbol_code'))))
        sr, ss = [], []
        for i in range(-1, hours // 24 + 2):  # Sonnenzeiten für den ganzen Prognosezeitraum (auch Vorschau)
            day = (t0 + dt.timedelta(days=i)).date()
            s = sun(p['lat'], p['lon'], day)
            sr.append(s[0] if s else day.isoformat() + 'T12:00')
            ss.append(s[1] if s else day.isoformat() + 'T12:00')
        out.append({'lat': p['lat'], 'lon': p['lon'], 'km': p['km'], 't0': t0.strftime('%Y-%m-%dT%H:%M'),
                    'T': T, 'S': S, 'P': P, 'G': Gu, 'C': C, 'sr': sr, 'ss': ss})
    if not out:
        return None
    # Fehlende Punkte (Abruffehler) aus dem vorherigen Stand übernehmen, damit keine Lücken entstehen
    want = {round(x[2], 2) for x in json.load(open(LEGS.route_file(ROUTE, 'pts')))}
    have = {round(w['km'], 2) for w in out}
    if prev and prev.get('wx'):
        for w in prev['wx']:
            if round(w['km'], 2) in want - have:
                out.append(dict(w, old=True))
                print('HINWEIS SMHI km', w['km'], 'aus vorherigem Stand übernommen')
    out.sort(key=lambda w: w['km'])
    return out

# ---------- Stand bauen ----------
def _safe(fn, name):
    try:
        return fn()
    except Exception as e:  # Parserfehler einer Quelle darf den Lauf nicht abbrechen
        print(f'FEHLER {name}: Auswertung fehlgeschlagen ({type(e).__name__}: {e})')
        return None

warns, vag, wx = _safe(build_warns, 'Warnungen'), _safe(build_vag, 'vagkollen'), _safe(build_wx, 'Wetter')
fails = [n for n, v in (('Warnungen', warns), ('vagkollen', vag), ('Wetter', wx)) if v is None]
MINSEC = 20 if ROUTE == 'north' else 5
if vag is not None and len(vag['secs']) < MINSEC:
    print('FEHLER vagkollen: nur', len(vag['secs']), 'Abschnitte, alter Stand bleibt')
    fails.append('vagkollen'); vag = None
for f in fails:
    print('FEHLER', f, '- alter Stand bleibt')
if prev is None and fails:
    if wx is None:
        sys.exit('FEHLER: keine Historie für diese Route und kein Wetter')
    prev = {'vaglagStamp': None, 'secs': [], 'incidents': [], 'warns': [], 'wx': wx}

def melde(t):
    print('MELDEN', t)
    snap.setdefault('alerts', []).append(t)

snap = {
    'built': NOW.strftime('%Y-%m-%dT%H:%M+00:00'),
    'route': ROUTE, 'leg': LEG['id'], 'start': ST['start'],
    'vaglagStamp': vag['stamp'] if vag else prev['vaglagStamp'],
    'secs': vag['secs'] if vag else prev['secs'],
    'incidents': vag['incidents'] if vag else prev['incidents'],
    'warns': warns if warns is not None else prev['warns'],
    'wx': wx if wx is not None else prev['wx'],
}
if fails:
    snap['stale'] = fails

# ---------- Beurteilung (von Claude je Lauf in work/assessment.json geschrieben) ----------
try:
    _a = json.load(open(W('assessment.json'), encoding='utf-8'))
    if _a.get('text'):
        snap['assessment'] = {'text': str(_a['text'])[:1500], 'conf': str(_a.get('conf', ''))[:60],
                              'level': _a.get('level') if _a.get('level') in ('ok', 'warn', 'bad') else 'warn'}
        print('ok Beurteilung übernommen:', snap['assessment']['conf'])
except FileNotFoundError:
    print('HINWEIS keine work/assessment.json – Karte ohne Beurteilung')
except Exception as e:
    print('HINWEIS work/assessment.json unlesbar:', e)

# ---------- Meldungen ----------
if prev:
    hot = re.compile(r'Olycka|Avstängning|Hinder|Bärgning|Djur')
    pk = {(i['type'], i['text']) for i in prev['incidents']}
    for i in snap['incidents']:
        if hot.search(i['type']) and (i['type'], i['text']) not in pk:
            melde(f"Neu: {i['type']} {i['text']} (km {round(i['k'])})")
    pw = {w['id']: w['lvl'] for w in prev['warns'] if w['route']}
    order = ['YELLOW', 'ORANGE', 'RED']
    for w in snap['warns']:
        if w['route'] and (w['id'] not in pw or order.index(w['lvl']) > order.index(pw[w['id']])):
            if w['lvl'] in ('ORANGE', 'RED') or w['id'] not in pw:
                melde(f"SMHI {w['lvlDe']}: {w['ev']} – {w['area']} (km {round(w['kFrom'])}–{round(w['kTo'])})")
    ps = {s['name']: s['status'] for s in prev['secs']}
    for s in snap['secs']:
        if 'Mycket besvärligt' in s['status'] and 'Mycket besvärligt' not in ps.get(s['name'], ''):
            melde(f"Abschnitt neu sehr schwierig: {s['name']}")
for i in untranslated:
    print('UNÜBERSETZT', i)
for f in fails:
    last = [s for s in same[-2:]]
    if len(last) == 2 and all(f in s.get('stale', []) for s in last):
        melde(f'Quelle {f} fehlt seit mindestens 3 Läufen in Folge – Karte zeigt älteren Stand')

# ---------- Historie + Ausdünnung ----------
if APPEND or not hist:
    hist.append(snap)
else:
    hist[-1] = snap

def keep_mask(times):
    """times: aufsteigend, UTC-datetimes. True = behalten."""
    keep, seen = [], set()
    for t in times:
        if NOW - t <= dt.timedelta(hours=48):
            keep.append(True)
            continue
        loc = t.astimezone(TZ)
        b = (loc.date(), loc.hour // 8)
        keep.append(b not in seen)
        seen.add(b)
    return keep

pt = lambda s: dt.datetime.fromisoformat(s['built'])
mask = keep_mask([pt(s) for s in hist])
hist = [s for s, k in zip(hist, mask) if k]
json.dump(hist, open(HIST_P, 'w'), separators=(',', ':'), ensure_ascii=False)

rawroot = os.path.join(ROOT, 'data', 'raw')
dirs = []
for d in sorted(os.listdir(rawroot)) if os.path.isdir(rawroot) else []:
    for hm in sorted(os.listdir(os.path.join(rawroot, d))):
        try:
            t = dt.datetime.strptime(d + hm, '%Y-%m-%d%H%M').replace(tzinfo=TZ)
        except ValueError:
            continue
        dirs.append((t, os.path.join(rawroot, d, hm)))
for (t, p), k in zip(dirs, keep_mask([t for t, _ in dirs])):
    if not k:
        shutil.rmtree(p)
for d in os.listdir(rawroot) if os.path.isdir(rawroot) else []:
    if not os.listdir(os.path.join(rawroot, d)):
        os.rmdir(os.path.join(rawroot, d))

# ---------- Seite ----------
D = dict(ST)
D['leg'] = LEG
D['legs'] = [{k: l.get(k) for k in ('id', 'title', 'depart', 'until', 'mode')} for l in CFG['legs']]
D['rangeKm'], D['chargeMin'] = CFG.get('rangeKm', 250), CFG.get('chargeMin', 45)
# Ladestopps auflösen: Ortsnamen -> Routen-km; Zahl n -> n Stopps gleichmäßig über die Fahrstrecke
_ch = LEG.get('charge', [])
_dir = LEG.get('dir', 1)
if isinstance(_ch, int):
    _rk = ST['routeKm']
    _d = [_rk * (i + 1) / (_ch + 1) for i in range(_ch)]
    D['charge'] = [{'n': None, 'k': round(d if _dir > 0 else _rk - d, 1)} for d in _d]
else:
    D['charge'] = [{'n': n, 'k': PLACEK[n]} for n in _ch if n in PLACEK]
# Gemeldete echte Position (config: leg.fix = {"t": "JJJJ-MM-TTTHH:MM", "at": Ort oder "k": km, "note"}):
# Karte und Beurteilung rechnen dann ab dort statt ab Fahrplan (gilt 18 h, neuere „Ich bin hier“-Position gewinnt).
_fx = LEG.get('fix')
D['fix'] = None
if _fx and _fx.get('t') and (_fx.get('k') is not None or _fx.get('at') in PLACEK):
    _ft = dt.datetime.fromisoformat(_fx['t'])
    if dt.timedelta(0) <= NOW.astimezone(LEGS.TZ).replace(tzinfo=None) - _ft <= dt.timedelta(hours=18):
        _fk = float(_fx['k']) if _fx.get('k') is not None else PLACEK[_fx['at']]
        D['fix'] = {'t': _fx['t'], 'k': _fk, 'note': _fx.get('note', '')}
D['pause'] = [{'n': x['n'], 'k': PLACEK[x['at']], 'min': x['min'], 'why': x.get('why')} for x in LEG.get('pause', []) if x['at'] in PLACEK]
# Teilstrecke (startAt/endAt = Ortsname): Fahrt beginnt/endet nicht am Routenende (z. B. Kalix → Örnsköldsvik)
D['k0'] = PLACEK.get(LEG.get('startAt'), 0 if _dir > 0 else ST['routeKm'])
D['k1'] = PLACEK.get(LEG.get('endAt'), ST['routeKm'] if _dir > 0 else 0)
if D['fix']:
    _ds = (lambda k: k - D['k0']) if _dir > 0 else (lambda k: D['k0'] - k)
    _f0 = _ds(D['fix']['k'])
    _endk = D['k1']
    _min = (_ds(_endk) - _f0) / LEG.get('speed', 80) * 60
    _min += D['chargeMin'] * sum(1 for c in D['charge'] if _f0 + 0.5 < _ds(c['k']) < _ds(_endk))
    _min += sum(z['min'] for z in D['pause'] if _f0 + 0.5 < _ds(z['k']) < _ds(_endk))
    _arr = dt.datetime.fromisoformat(D['fix']['t']) + dt.timedelta(minutes=_min)
    print(f"POSITION gemeldet {D['fix']['t'][11:]} bei km {round(_f0)} ({D['fix']['note']}); Ankunft {LEG.get('to')} "
          f"ab dort ca. {_arr:%H:%M} (Ø {LEG.get('speed', 80)} km/h, offene Ladestopps/Pausen eingerechnet). Beurteilung danach richten.")
page_snaps = [dict(s) for s in hist if s.get('route', 'north') == ROUTE]
# Seite schlank halten: Wetter nur für Stände der letzten 24 h mitgeben (Repo behält alles)
for s in page_snaps[:-1]:
    if NOW - pt(s) > dt.timedelta(hours=24):
        s['wx'] = None
    # Warnungs-Geometrien abseits der Route nur im neuesten Stand (Seitengröße)
    s['warns'] = [w if w.get('route') else dict(w, geom=None) for w in s['warns']]
D['snaps'] = page_snaps
os.makedirs(os.path.join(ROOT, 'out'), exist_ok=True)
page = open(G('template.html'), encoding='utf-8').read().replace('__DATA__', json.dumps(D, separators=(',', ':'), ensure_ascii=False), 1)
open(os.path.join(ROOT, 'out', 'index.html'), 'w', encoding='utf-8').write(page)
print(f"ok Stand {snap['built']} | {len(snap['secs'])} Abschnitte | {len(snap['incidents'])} Störungen | "
      f"{sum(w['route'] for w in snap['warns'])}/{len(snap['warns'])} Warnungen auf Route | {len(hist)} Stände | "
      f"{len(page)//1024} KB")
