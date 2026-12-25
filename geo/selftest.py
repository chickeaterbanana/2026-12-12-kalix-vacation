#!/usr/bin/env python3
"""Offline-Test vor jeder Code-Änderung an geo/: baut die Karte in einer Kopie des Repos für mehrere
Zeitpunkte der Reise aus den neuesten Rohdaten. Ändert das echte Repo nicht.

Aufruf (Repo-Wurzel): python3 -I geo/selftest.py [JJJJ-MM-TTTHH:MM ...]
"""
import glob, gzip, json, os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIMES = sys.argv[1:] or ['2026-12-13T19:30', '2026-12-15T12:00', '2026-12-21T20:00', '2026-12-22T12:00',
                         '2026-12-23T02:00', '2026-12-23T12:00', '2026-12-24T12:00', '2026-12-24T16:00', '2026-12-25T12:00', '2026-12-25T15:00', '2026-12-26T12:00', '2026-12-27T10:00']
EXPECT = {'2026-12-13T19:30': 'hin', '2026-12-15T12:00': 'kalix', '2026-12-21T20:00': 'kalix', '2026-12-22T12:00': 'rueck1',
          '2026-12-23T02:00': 'rueck1b', '2026-12-23T12:00': 'rueck1b', '2026-12-24T12:00': 'rueck1c', '2026-12-24T16:00': 'rueck2', '2026-12-25T12:00': 'hasloh', '2026-12-25T15:00': 'rueck3',
          '2026-12-26T12:00': 'hasloh', '2026-12-27T10:00': 'hasloh'}
bad = 0
with tempfile.TemporaryDirectory() as tmp:
    rep = os.path.join(tmp, 'r')
    shutil.copytree(ROOT, rep, ignore=shutil.ignore_patterns('.git', 'out', 'work'))
    raw = sorted(glob.glob(os.path.join(rep, 'data/raw/*/*/weather.json.gz')))[-1]
    d = os.path.dirname(raw)
    os.makedirs(os.path.join(rep, 'work'))
    shutil.copy(os.path.join(d, 'warnings.json'), os.path.join(rep, 'work/in_warnings.json'))
    open(os.path.join(rep, 'work/in_vagkollen.html'), 'wb').write(gzip.open(os.path.join(d, 'vagkollen.html.gz')).read())
    open(os.path.join(rep, 'work/in_weather.json'), 'wb').write(gzip.open(raw).read())
    for t in TIMES:
        r = subprocess.run([sys.executable, '-I', 'geo/build.py', '--no-append'], cwd=rep, capture_output=True, text=True,
                           env=dict(os.environ, KALIX_NOW=t))
        page = open(os.path.join(rep, 'out/index.html'), encoding='utf-8').read() if r.returncode == 0 else ''
        if os.environ.get('SELFTEST_OUT') and page:
            open(os.path.join(os.environ['SELFTEST_OUT'], t.replace(':', '') + '.html'), 'w', encoding='utf-8').write(page)
        m = re.search(r'"leg":\{"id":"([^"]+)"', page)
        leg = m.group(1) if m else None
        ok = r.returncode == 0 and '__DATA__' not in page and (t not in EXPECT or EXPECT[t] == leg)
        bad += not ok
        print(('ok   ' if ok else 'FEHL '), t, 'Abschnitt', leg, '|', (r.stdout.strip().splitlines() or [''])[-1][:150])
        if not ok:
            print(r.stdout[-1500:], r.stderr[-1500:])
print('SELFTEST', 'bestanden' if not bad else f'{bad} Fehler')
sys.exit(1 if bad else 0)
