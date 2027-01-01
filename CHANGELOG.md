# Changelog

Alle nennenswerten Änderungen an Automationscheck. Versionen folgen [Semantic Versioning](https://semver.org/lang/de/).

## Unveröffentlicht

### Tests

- Neue Tests für das Einlesen der Schreibweisen (`tests/engine/test_model.py`), je Fall „wird gefunden“ und „wird zu Recht nicht gemeldet“: Dienstaktionen für Rollos, Schlösser, Alarmanlagen, Klima, Auswahlfelder, Zahlen, Timer und Ventile, feste Auslöser (Uhrzeit, Sonne mit Versatz, Ereignis, Start von Home Assistant), alle Schreibweisen des Ziels (Liste, unter `data`, altes `service:`, kommagetrennt), die ältere Schreibweise einer ganzen Automation, Aktionen innerhalb von `sequence`, `parallel`, `default` und `if`, die Tastenauslöser `button.held` und `button.hold_ended`, Vorlagen-Auslöser und eine unbekannte zweckgebundene Bedingung.
- Der Testlauf mit Python 3.14 brach im Aufbau ab, weil `habluetooth` 10 eine Funktion umbenannt hat, die das Testpaket noch braucht. `requirements_test.txt` hält `habluetooth` für Python 3.14 jetzt unter Version 10.
- Kommentar in der CI berichtigt: Der Lauf mit Python 3.14 prüft gegen das neueste Home Assistant, das das Testpaket unterstützt. Das kann hinter dem aktuellen Release liegen.

## 0.1.1 – 2026-12-01

### Neu

- Eigenes Symbol (hell und dunkel) unter `custom_components/automationscheck/brand/`. Home Assistant (ab 2026.3) zeigt es bei der installierten Integration statt des Platzhalters. Die HACS-Prüfung in der CI läuft damit ohne Ausnahme für Marken-Bilder – eine Voraussetzung für die Aufnahme in den Katalog.

### Geändert

- README: Installation über den Marketplace beschrieben, der ab Home Assistant 2026.11 HACS ersetzt.
- Reparaturen: Jede Meldung endet mit „Öffnen:“ und Links direkt in den Editor der beteiligten Automationen und Skripte (nur für Automationen mit `id`, die der Editor öffnen kann).
- Gegenspieler ohne einschränkende Bedingung zeigen „Situation: immer – keine weitere Bedingung“ statt „Situation: –“.
- Bei Gegenspielern nennt der gemeinsame Auslöser jetzt auch die Art eines zweckgebundenen Auslösers, z. B. `light.flur` (light.turned_on).
- Zweckgebundene Bedingungen, die den Zustand prüfen (z. B. `switch.is_on`/`switch.is_off`, `lock.is_locked`, `alarm_control_panel.is_armed_away`, `select.is_option_selected`), zählen jetzt wie `condition: state`. Zwei Automationen, die sich über solche Bedingungen ausschließen, gelten nicht mehr als Gegenspieler, auch nicht im Sonst-Zweig eines `if`.

### Behoben

- Ein einfacher und ein doppelter Druck auf dieselbe Taste galten als gleichzeitig. Das ergab falsche Gegenspieler, wenn eine Automation beim einfachen und eine andere beim doppelten Druck handelt (`button.pressed` mit `press_count`, ab Home Assistant 2026.12). Ebenso werden jetzt verschiedene `event_type` bei `event.received` und verschiedene Betriebsarten bei `climate.hvac_mode_changed`, `humidifier.mode_changed` und `water_heater.operation_mode_changed` unterschieden.
- Zweckgebundene Auslöser wie `light.turned_on` und `light.turned_off` auf derselben Entität galten als gleichzeitig. Das ergab falsche Gegenspieler, etwa wenn eine Automation beim Einschalten und eine andere beim Ausschalten handelt. Auch ihre Dauer unter `options:` wird jetzt berücksichtigt.
- Kann die Analyse eine einzelne Automation nicht lesen, etwa wegen einer neuen Schreibweise, steht sie jetzt im Sensor unter den nicht prüfbaren Automationen, und die übrigen werden weiter geprüft. Bisher brach die ganze Prüfung ab.
- Eine Vorlage in der Dauer eines Auslösers (z. B. `for: {minutes: "{{ … }}"}`) hat die ganze Prüfung abgebrochen. Solche Automationen werden jetzt normal geprüft.
- Dauern (`for:`) werden wie in Home Assistant gelesen: `"00:05"` sind 5 Minuten, und `00:00:00` zählt wie keine Dauer. Gegenspieler mit gleicher Dauer in unterschiedlicher Schreibweise werden dadurch erkannt.
- Kommandozeile: Eine fehlende oder unlesbare Datei und ungültiges JSON ergeben jetzt eine klare Fehlermeldung (Exit-Code 2) statt eines Python-Tracebacks.

### Tests

- Die Tests laufen in der CI zusätzlich mit Python 3.14 gegen das aktuelle Home Assistant, bisher nur gegen Home Assistant 2026.2.
- Tests für die Kommandozeile (`engine/cli.py`): Laden von Exporten als Liste oder Objekt, Namensauflösung, Optionen, alle Befundarten im Bericht, „Viele Köche“, der dokumentierte Aufruf `python -m engine.cli` und Fehlerfälle.
- Tests für die Diagnosedaten über die echte Diagnose-Schnittstelle von Home Assistant, auch vor der ersten Prüfung.
- Frühwarntest, ob Home Assistant die Automationskonfiguration noch als `raw_config` bereitstellt, und Test, dass nicht lesbare Automationen als „übersprungen“ gemeldet werden statt die Prüfung abzubrechen.
- Abdeckung von 76 % auf 85 %.

## 0.1.0 – 2026-11-03

Erste Version.

- Findet Gegenspieler, Schleifen, Selbstauslösungen, unbekannte Trigger-IDs und Auslöser ohne Wirkung in Automationen und Skripten.
- Berücksichtigt Bedingungen, Trigger-Werte (`to`/`from`), Optionen von Auswahlfeldern, Wartezeiten, aufgerufene Skripte und Blueprints.
- Meldet Fehler und Warnungen als Reparaturen; Hinweise optional.
- Sensor mit Anzahl und Liste der Befunde, Aktion `automationscheck.run`, Diagnosedaten.
- Prüft nach dem Start, nach dem Speichern von Automationen oder Skripten und alle 6 Stunden.
- Verändert keine Automationen.
- Kommandozeile zur Analyse eines JSON-Exports.
