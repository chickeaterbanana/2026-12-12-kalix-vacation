#!/usr/bin/env python3
"""Committen und pushen mit Konfliktlösung für data/history.json.

Aufruf (Repo-Wurzel): python3 -I geo/push.py "Lauf HH:MM"
- git add geo data RUN.md, commit, push auf main (bis zu 4 Versuche mit Wartezeit).
- Wird der Push abgelehnt (jemand anders hat gepusht), wird origin/main geholt und neu aufgesetzt.
  history.json: Vereinigung beider Listen nach 'built' (bei gleichem 'built' gewinnt der eigene Stand),
  danach zeitlich sortiert. Andere Konflikte: fremder Stand für geo/, eigener für data/raw/.
"""
import json, os, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HP = 'data/history.json'


def git(*a, check=True):
    r = subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(f"git {' '.join(a)}: {r.stderr.strip()[:300]}")
    return r


def merge_hist(mine, theirs):
    by = {s['built']: s for s in theirs}
    by.update({s['built']: s for s in mine})
    return [by[k] for k in sorted(by)]


def main():
    msg = sys.argv[1] if len(sys.argv) > 1 else 'Lauf'
    target = 'main'
    git('add', 'geo', 'data', 'RUN.md')
    if git('diff', '--cached', '--quiet', check=False).returncode:
        git('commit', '-q', '-m', msg)
    for i in range(4):
        r = git('push', '-q', 'origin', f'HEAD:{target}', check=False)
        if r.returncode == 0:
            print('ok gepusht:', git('rev-parse', '--short', 'HEAD').stdout.strip())
            return 0
        print('HINWEIS Push abgelehnt, Versuch', i + 1, ':', r.stderr.strip()[:200])
        if git('fetch', '-q', 'origin', target, check=False).returncode:
            time.sleep(2 ** (i + 1)); continue
        mine = json.load(open(os.path.join(ROOT, HP)))
        theirs = json.loads(git('show', f'origin/{target}:{HP}').stdout)
        # eigenen Commit auf origin/main neu aufsetzen: Dateien merken, zurücksetzen, wieder anwenden
        own = git('diff', '--name-status', f'origin/{target}', 'HEAD').stdout
        git('reset', '-q', '--soft', f'origin/{target}')
        git('reset', '-q')  # Index leeren, Arbeitsbaum = eigener Stand
        # geo/-Änderungen anderer (z. B. Code-Fixes) nicht überschreiben, nur Daten übernehmen
        changed_geo = [l.split('\t')[-1] for l in own.splitlines() if l.split('\t')[-1].startswith('geo/')]
        TRP = 'geo/translations.json'
        tr_mine = json.load(open(os.path.join(ROOT, TRP)))
        if changed_geo:
            git('checkout', f'origin/{target}', '--', *changed_geo, check=False)
        git('checkout', f'origin/{target}', '--', 'data/raw', check=False)  # fremde Rohdaten nicht löschen
        tr = json.load(open(os.path.join(ROOT, TRP)))  # Übersetzungen: Vereinigung
        tr.update({k: v for k, v in tr_mine.items() if k not in tr})
        json.dump(tr, open(os.path.join(ROOT, TRP), 'w'), ensure_ascii=False, indent=1)
        json.dump(merge_hist(mine, theirs), open(os.path.join(ROOT, HP), 'w'), separators=(',', ':'), ensure_ascii=False)
        git('add', '-A', 'data', TRP)
        if git('diff', '--cached', '--quiet', check=False).returncode:
            git('commit', '-q', '-m', msg + ' (nach Konflikt zusammengeführt)')
        time.sleep(2 ** i)
    print('FEHLER Push nach 4 Versuchen fehlgeschlagen')
    return 1


if __name__ == '__main__':
    sys.exit(main())
