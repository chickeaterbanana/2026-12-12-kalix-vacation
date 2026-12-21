# Stündlicher Lauf: Wetter- und Straßenkarte (bis 27.12.2026)

Jeder Lauf startet in einer frischen Cloud-Session. Zustand und Rohdaten liegen nur in diesem Repo.
Commits und Pushes auf `main` sind von Bjarne freigegeben, keine Rückfrage nötig.

## Ablauf

1. **Ende prüfen.** Ist es nach dem 27.12.2026 23:59 (Europe/Stockholm): den eigenen Zeitplan
   „Wetterkarte stündlich (bis 27.12.)“ mit `update_trigger enabled=false` abschalten, kurz melden, Ende.
2. **Repo aktuell holen** (`git pull --rebase` bzw. frisch klonen), im Repo-Wurzelordner arbeiten.
3. **Abrufen:** `python3 -I geo/fetch.py`. Holt per curl SMHI-Warnungen, SMHI-Punktprognosen (geo/pts.json)
   und vagkollen.se/vaglag/e4 und legt die Originale unter `data/raw/JJJJ-MM-TT/HHMM/` ab.
   Bei `FEHLER <Quelle>`: Firecrawl-Scrape derselben URL (`formats: ["rawHtml"]`, `maxAge: 0`) und das
   Ergebnis als `work/in_warnings.json` / `work/in_vagkollen.html` speichern (Wetter: ein JSON je Punkt,
   zusammen als `work/in_weather.json` im Format `[{lat, lon, km, data}]`). Geht auch das nicht, weiter:
   build.py behält dann den alten Stand dieser Quelle und markiert ihn als veraltet.
4. **Bauen:** `python3 -I geo/build.py`. Hängt den Stand an `data/history.json` an und dünnt aus
   (letzte 48 h stündlich, älter ein Stand je 8 h; dasselbe für `data/raw/`). Schreibt `out/index.html`.
5. **Übersetzen:** Für jede Zeile `UNÜBERSETZT <id>` in `geo/translations.json` einen Eintrag
   `"<id>": {"ev", "area", "what", "affect"}` sachlich auf Deutsch anlegen (Originaltext in
   `work/in_warnings.json`, warningAreas[].id), dann `python3 -I geo/build.py --no-append`.
5b. **Ehrliche Beurteilung (jeder Lauf):** Nach dem Bauen `out/index.html`-Daten bzw. `data/history.json`
   (letzter Stand) und `geo/config.json` ansehen und `work/assessment.json` schreiben:
   `{"text": "...", "conf": "hoch|mittel|niedrig (NN %)", "level": "ok|warn|bad"}`, dann
   `python3 -I geo/build.py --no-append`. Frage: Wie realistisch ist der Plan der aktiven bzw. nächsten Fahrt
   (Abfahrt, Ankunft, Ladestopps, Ankunft vor Check-in/Fristen)? 2–4 Sätze, Deutsch, konkret mit Zahlen,
   nichts beschönigen. **Gibt build.py eine Zeile `POSITION gemeldet …` aus (config `fix`), gilt diese echte Position
   und die Ankunft ab dort, nicht der Fahrplan; die `note` dort (z. B. Bjarnes eigene Erwartung) nennen.** Einbeziehen: Straßenzustand und Warnungen auf der Route, Tiefstwerte, Tageslicht,
   Unfälle/Sperrungen, und vor allem Reichweite und Ladestopps: Fahrzeug ist der NEUE BMW i3 50 xDrive (Neue Klasse),
   ca. 108,7 kWh netto, bis 400 kW Ladeleistung; Bjarnes realer Verbrauch ca. 21 kWh/100 km, bei −15 °C
   24–25 kWh/100 km, also ca. 350 km je Ladeetappe 10–80 % bei Frost (Hamburg–Stockholm: 3 Stopps).
   **Rückfahrt seit 21.12. in zwei Tagen** (Bjarne, 21.12.): Di 22.12. Kalix ab 09–10 Uhr (Plan 09:30) mit nur ca. 59 % ab Hotel
   (App-Stand 19.12. 16:13, Kälteverlust seitdem möglich; App-Reichweite 326 km ist kein Frostwert), daher zuerst IONITY Töre
   (26 km) auf 80 %, dann IONITY Skellefteå, Übernachtung Scandic Örnsköldsvik (~445 km). Mi 23.12. Örnsköldsvik ab ~08:30, IONITY Sundsvall und
   Uppsala, Ziel Nacka (~524 km), zusätzliche Nacht 23.→24.12. in Nacka. **Ladestand am Mi prüfen:** Skellefteå→Örnsköldsvik
   ~245 km; mit 80 % ab Skellefteå kommt man bei Frost mit ~25 % an, das reicht nicht sicher für 150 km bis Sundsvall.
   In Örnsköldsvik gibt es keine IONITY (andere Schnelllader dort laut Open Charge Map, unbestätigt) – also in Skellefteå
   höher laden oder in Örnsköldsvik laden; das in der Beurteilung offen ansprechen, solange nichts anderes bekannt ist.
   Kalix–Töre war am 21.12. glatt.
   Prüfen, ob Zahl und Abstand der eingeplanten IONITY-Stopps (25 min) dazu passen und ob die Säulen auf
   der Route liegen. Passt der Plan nicht (z. B. zu wenige Ladestopps), das klar sagen und
   „bad“ setzen. Konfidenz = wie sicher du dir bei dieser Einschätzung bist. Im Aufenthalt: Beurteilung der
   nächsten Fahrt plus Wetterlage in Kalix.
6. **Prüfen:** mindestens 20 Abschnitte, keine UNÜBERSETZT-Zeile mehr.
7. **Veröffentlichen:** `publish_files` auf Slug `388b1a4f-58dd-42ea-8401-c13741122a5a`, Datei
   `out/index.html` als `index.html`, `mode: patch`, Label „Stand HH:MM“. Vorher `get_artifact` für
   `base_version` und `read`; ist `read` nicht `owner`, denselben Wert als `shared_live` mitgeben.
   Immer dieses Artefakt, nie ein neues: der Link ist mit Gästen geteilt.
   Wird der Aufruf wegen „outside guests … send the same call again“ abgelehnt: genau denselben Aufruf
   genau einmal wiederholen.
8. **Committen und pushen:** `python3 -I geo/push.py "Lauf HH:MM"`. Das Skript committet, pusht auf `main` und
   löst einen Push-Konflikt selbst (history.json und translations.json werden vereinigt, fremde Code-Änderungen
   unter geo/ bleiben erhalten, bis zu 4 Versuche). Meldet es `FEHLER`, in der Abschlussnachricht nennen.
9. **Nicht benachrichtigen.** Bjarne will von den Läufen keine Benachrichtigung (keine Push-Nachricht,
   keine Nachricht an andere Threads oder den Projekt-Chat), auch nicht bei Quellenausfall (build.py meldet
   „fehlt seit mindestens 3 Läufen“, die Karte zeigt das selbst). MELDEN-Zeilen nur in der kurzen
   Abschlussnachricht dieses Laufs nennen.
10. **Thread am Ende auflösen** (set_thread_resolved), damit die stündlichen Läufe die Übersicht nicht füllen.

`work/` und `out/` werden nicht committet.

Ziel, Meldekriterien und Sonderläufe (z. B. Abfahrts-Fazit) stehen im Prompt-Dokument
https://claude.ai/artifact/LShw4RWnZj17h1ycmv8ieM; was dort steht, hat Vorrang.

## Robustheit (seit 13.12.)
- fetch.py: 3 Versuche je Abruf mit wachsender Pause; prüft, dass Warnungen eine Liste und Prognosen eine Zeitreihe sind.
- build.py: Fällt das Auswerten einer Quelle mit einer Ausnahme aus, gilt sie als fehlend (alter Stand, `stale`), der Lauf geht weiter.
  Fehlende SMHI-Punkte werden aus dem vorherigen Stand übernommen (`old`).
- SMHI snow1g: ab ca. 2,5 Tagen 3-h- und 6-h-Schritte; der Niederschlag ist die Summe über den Schritt und wird auf die Stunden verteilt.
- **Echte Position:** Meldet Bjarne, wo er ist (Ort, Plus Code, Koordinaten), im aktiven Abschnitt `fix` setzen:
  `{"t": "JJJJ-MM-TTTHH:MM", "k": Routen-km (oder "at": Ortsname), "note": "..."}`. Gilt 18 h; build.py gibt dann
  `POSITION gemeldet …` mit Ankunft aus. Routen-km = nächster Punkt von `line` in static*.json (`lk`).
- **Code-Änderungen an geo/** nur nach `python3 -I geo/selftest.py` (baut in einer Kopie für 8 Zeitpunkte 13.–27.12.).

## Reiseabschnitte (seit 12.12. abends)
- `geo/config.json` → `legs`: hin (13.12. 06:30 Stockholm→Kalix), kalix (Aufenthalt bis 22.12. 09:29, Vorschau auf rueck1 ab 72 h vorher), rueck1 (Di 22.12. 09:30 Kalix→Örnsköldsvik, Laden Skellefteå, bis 22.12. 23:59), rueck1b (Mi 23.12. 08:30 Örnsköldsvik→Stockholm/Nacka, Laden Sundsvall und Uppsala, bis 23.12. 23:59; nachts davor zeigt die Karte schon diese Fahrt), sthlm (Aufenthalt Nacka, Vorschau auf rueck2), rueck2 (26.12. 09:00 Stockholm→Hasloh über Øresund- und Storebælt-Brücke, Jütland, A7; Ankunft spätestens 22:00; bis 27.12. 03:59), hasloh (angekommen, Hinweis Sixt-Rückgabe 13:30; keine SMHI-Prognose in DE). Teilstrecken über `startAt`/`endAt` (Ortsname aus static*.json); die Karte rechnet Zeiten, Abschnitte, Tiefstwert und Tageslicht nur für diese Teilstrecke. `geo/legs.py` wählt den aktiven Abschnitt nach Uhrzeit; fetch.py und build.py nutzen dessen Route.
- Route `north`: static/pts/sections.json (OSRM). Route `south`: *_south.json, **Näherung aus Wegpunkten** (OSRM war nicht erreichbar), km auf die gemessenen 1.054 km skaliert. SMHI-Punkte in DK/DE dürfen fehlen (fetch.py überspringt sie).
- Ladestopps (`charge`, 3 je Etappe à `chargeMin` 25 min, IONITY), optionale feste Pausen (`pause`, z. B. Fähre), Ø-Tempo-Vorgabe (`speed`) fließen in die Durchfahrtszeiten.
- Testen ohne Netz: Rohdaten nach work/in_* kopieren und `KALIX_NOW=2026-12-21T10:00 python3 -I geo/build.py --no-append` in einer **Kopie** des Repos (build.py dünnt data/raw aus).
