# CONTEXT.md

## Stand 28.11.2026

- **Auto-Updater war seit 13.05. still ausgefallen** (PC lief 6 Commits hinter `main`, Playwright-Fix und Kino-6/7-Änderung fehlten). Ursache: Dienst läuft als `LocalSystem`, Ordner gehört `Projektion` → Git „dubious ownership"; der Code meldete das nur auf DEBUG. Fix am PC: `git config --system --add safe.directory C:/Users/Projektion/Server-Neustart` + `Restart-Service CinemaReboot`. Danach zog der Dienst die 6 Commits (PC auf `7afd7a7`), `FETCH_HEAD` wird wieder geschrieben.
- **Updater meldet Fehler jetzt laut**: WARNING im Log, Telegram-Alarm nach 10 Fehlschlägen in Folge (5 Minuten), Info bei Wiederherstellung (`updater.py`, `main.py`).
- **Reboots geprüft**: Donnerstage 12.11., 19.11., 26.11.2026 liefen für alle 10 aktiven Kinos (01–05, 08, 09, 11–13) erfolgreich, 05:05 und 05:10 Uhr, ca. 250 s je Kino. Kino 06, 07, 10 sind in `config.yaml` deaktiviert.
- **Telegram-Token im Log**: `urllib3` schrieb auf DEBUG jede `getUpdates`-URL samt Token in die Logdatei. Jetzt: Masken-Formatter in `logger_setup.py`, `urllib3` ab WARNING. Der Token stand bis dahin in den Logs der letzten 21 Tage; ein Austausch über BotFather bleibt Entscheidung des Betreibers.
- **Logs**: 22 Dateien, ca. 20 MB, durch Rotation begrenzt (21 Tage). Am 26.11. waren 52 % der Zeilen `urllib3`, 22 % „Monitor pausiert" (Health-Monitor, jede Minute) und 21 % die Hauptschleife (jede Minute). Die Datei wird jetzt ab INFO geschrieben (DEBUG nur mit `--verbose`), zusätzlich gibt es `logs/cinema_events.log` mit 365 Tagen Aufbewahrung für Warnungen, Fehler, Reboot-Ergebnisse, Updates und Lampenchecks.
- **Doppelinstanz**: Jeder Dienst hat genau eine Kette `nssm → pythonw → pythonw`, nur ein Prozess hält Port 47392. Sehr wahrscheinlich der venv-Starter, noch nicht per Programmpfad belegt (siehe CLAUDE.md).
- **Netzwerk**: PC hängt im Techniknetz (172.20.0.0/16, Kino n hat Server `172.20.(20+n).11` und Projektor `172.20.(20+n).21`) und im Kassennetz (192.168.2.0/24). Ping am 28.11.: alle 13 Server erreichbar, Projektoren 10 von 13 (nicht erreichbar: Kino 06, 07, 10).
- **Kino 06, 07, 10 (Info vom Betreiber, umgesetzt am 28.11.2026)**: Christie-Laser-Projektoren mit eingebautem Server. Neustart während Vorstellung oder Ingest wird nicht verhindert → kein automatischer Neustart, keine Lampenprüfung, kein Health-Monitor. 06/07 dauerhaft, Kino 10 ist ein Leihgerät und wird Anfang Januar 2027 wieder durch Barco + Doremi ersetzt; dann alles wieder freigeben. `cinema_overrides.yaml` enthält jetzt 06, 07 und 10 (`type: "pending"`); im Telegram-Menü „Sofort-Reboot" erscheinen sie nicht mehr. Kino 10 steht in der `config.yaml` des PCs außerdem schon auf `enabled: false` und wurde an den Donnerstagen 12.–26.11. nicht neu gestartet. Es wird nichts Neues eingeschaltet, nur ausgenommen. Geplant danach: Christie-Zustand (grün/gelb/rot) per Telegram überwachen, Modell und Protokoll erst recherchieren.
- **Kino 08 gehärtet (`ims3000.py`)**: Logs vom 12.–26.11. zeigen, dass im Ruhezustand nach dem Reboot-Klick **kein** Dialog erscheint, sondern direkt der Countdown. Deshalb wird jetzt **jeder** Dialog abgelehnt (vorher wurden unbekannte bestätigt). Auf Dialog oder Countdown wird bis 15 s gewartet (`wait_for_timeout`, damit Playwright Dialoge zustellt). Kommt keins von beiden, zählt es nur als Reboot, wenn der Server binnen 120 s nicht mehr antwortet, sonst `ui_unclear` statt falschem Erfolg. Mit Attrappe getestet, nicht gegen den echten Server.
- **Offen bei Kino 08**: Der Pre-Check meldet im Ruhezustand `No-Playback=True` und `Playback-Aktiv=True`; ob „No playback in progress" bei laufendem Film wirklich verschwindet, ist nur durch einen Commit von März belegt und nicht neu geprüft. Die Christie-Laserprüfung liefert „Kein Laser-StatusItem gefunden" und schützt daher nicht; der Server-Dialog ist die Hauptsicherung. `_handle_popup` ist definiert, wird aber nie aufgerufen.
- **Offen**: Kino 10 meldet donnerstags 20:00 einen SNMP-Timeout im Lampencheck.

## Erledigt

- **Bug 1 behoben**: `reset_for_new_day()` in `state_manager.py` — hat bisher `in_progress`-Kinos aus abgestürzten Vorläufen (andere Tage) niemals zurückgesetzt → 12 von 13 Kinos seit 16. April nicht rebootet. Fix: nur laufende Prozesse desselben Tages schützen (`last_attempt_at[:10] == today`).
- **Bug 2 behoben**: `_run_loop()` in `telegram_controller.py` — Exception-Handler umschloss den gesamten Update-Batch; ein Fehler ließ alle verbleibenden Updates fallen → Bot reagierte nicht mehr. Fix: Exception-Handler per-Update in die for-Schleife verschoben.
- **Bug 3 (defensiv) behoben**: Cancel-Handler in `lamp_controller.py` — rief nur `_ld_reset()` auf, nicht `_dm.reset()`. Fix: `self._dm.reset()` ergänzt.
- **State zurückgesetzt**: Alle 13 Kinos für Donnerstag 30.04.2026 manuell auf `idle` zurückgesetzt (state.json).
- **Alle 13 Kinos erfolgreich neu gestartet** am 30.04.2026 nach Programm-Neustart.
- **Kino 05 `in_progress` erklärt**: Reboot-Befehl wurde um 06:53 gesendet, aber das Programm wurde während Schritt 4 (Warte auf Wiederherstellung) durch ein Auto-Update neugestartet → `set_success()` nie aufgerufen. Physisch läuft der Server korrekt.
- **Bug 4 behoben**: Retry-jede-Minute-Bug in `scheduler.py` — wenn ein Kino durch Playback/Transfer blockiert war und die Retry-Zeit außerhalb des Wartungsfensters lag (`next_retry=None`), fiel `is_due()` in den Planungs-Modus und gab jeden Loop-Zyklus (60s) `True` zurück → versuchte jede Minute zu rebooten. Fix: explizite Prüfung auf `BLOCKED_BY_PLAYBACK`/`BLOCKED_BY_TRANSFER` ohne Retry → sofort `False`.
- **Feature**: Adaptives Retry-Intervall in der letzten Stunde des Wartungsfensters (commit 1abf4b2) — in den letzten 60 Minuten wird alle 15 Minuten statt alle 60 Minuten versucht. Konfigurierbar via `short_retry_interval_minutes` (Standard 15) und `short_retry_threshold_minutes` (Standard 60) in config.yaml.
- **Einzelinstanz-Lock versucht** (Commits 510dfb3, 7ce4bc5): Named Mutex via ctypes, dann TCP-Socket auf Port 47392 — beide Ansätze greifen technisch, lösen aber das Doppelinstanz-Problem nicht vollständig (Root Cause ungeklärt). Siehe ausführliche Analyse unten.
- **Watchdog implementiert** (Commits 1c71a7b, f51fc7d): `watchdog_cinema.py` überwacht den Cinema-Server via TCP-Verbindungscheck und sendet bei Absturz sofort eine Telegram-Benachrichtigung. Gestartet über `start_watchdog_hidden.vbs` ohne CMD-Fenster. Fix: `bind()` → `connect()` — Watchdog hatte zunächst denselben Port (47392) wie der Single-Instance-Lock gebunden → Port-Konflikt. Mit `connect()` wird nur geprüft ob der Server erreichbar ist, ohne einen eigenen Port zu belegen.
- **Auto-Updater vereinfacht** (Commit 6111998): `os.execv()` durch `sys.exit(0)` ersetzt. NSSM erkennt den Exit-Code 0 als sauberes Beenden und startet den Dienst automatisch neu — kein manueller Subprocess-Spawn mehr nötig, kein Risiko einer zweiten Instanz durch den Updater selbst.
- **Git-Pfad-Fix für NSSM** (Commit fd361b4): Neue Funktion `_find_git()` in `updater.py` sucht git.exe explizit unter `C:\Program Files\Git\cmd\git.exe` — NSSM-Dienste erben keinen vollständigen Windows-PATH, weshalb `git` als Befehl nicht gefunden wurde und der Auto-Updater still fehlschlug.
- **Auto-Updater funktioniert bestätigt** (11.05.2026): Telegram-Benachrichtigung „🔄 Update installiert – 1 neuer Commit(s) geladen" erfolgreich empfangen. Der komplette Zyklus (fetch → pull → sys.exit(0) → NSSM-Neustart → Startmeldung) funktioniert korrekt.
- **Server auf `main` migriert** (11.05.2026): Server-Branch war noch auf dem gelöschten Feature-Branch `claude/cinema-server-reboot-tool-18JjP`. Manuell auf `main` gewechselt (`git checkout main && git pull origin main`) — 61 Commits nachgezogen, alle 33 Dateien aktuell.
- **Playwright-Browser-Fix** (14.05.2026): `playwright==1.58.0` benötigt `chromium_headless_shell-1208` — Binary fehlte im SYSTEM-Profil (`C:\WINDOWS\system32\config\systemprofile\AppData\Local\ms-playwright\`), da NSSM den Dienst als SYSTEM ausführt aber `playwright install chromium` nie als SYSTEM gelaufen war. Alle 13 Kinos schlugen heute Morgen ab 05:00 Uhr fehl. Manueller Fix via `schtasks` als SYSTEM. Dauerhafter Fix (Commit 3cafddc): `main.py` führt beim Start automatisch `playwright install chromium` aus — kein manueller Eingriff mehr nötig wenn Playwright-Version sich ändert.
- **Kino 6 & 7 herausgenommen** (26.06.2026, PR #6+#7): Kino 6 und 7 haben neue Laser-Projektoren mit noch unbekannter Web-UI. Neuer Typ `"pending"` und `reboot_cinemas`-Property in `config.py` filtert diese aus Scheduler, Sofort-Reboot und Abschlussberichten heraus. `lamp_config.py` schließt pending-Kinos explizit aus — schützt SNMP-Lampencheck (20:00 Uhr) und Health-Monitor. Neue committable `cinema_overrides.yaml` setzt kino06/07 beim Start automatisch auf `"pending"` — keine manuelle config.yaml-Änderung nötig. Override-Mechanismus (`_apply_overrides`) in Config und LampConfig lädt die Datei vor Validierung/Projektor-Filter. Status-Anzeige und State-Reset bleiben für alle Kinos aktiv.

## Geänderte Dateien (gesamt)

- `cinema_reboot/state_manager.py` — `reset_for_new_day()`: `IN_PROGRESS`-Schutz nur für heutigen Tag
- `cinema_reboot/telegram_controller.py` — `_run_loop()`: per-Update Exception-Handling statt per-Batch
- `cinema_projector/lamp_controller.py` — Cancel-Handler: `self._dm.reset()` ergänzt
- `cinema_reboot/scheduler.py` — `is_due()`: BLOCKED-ohne-Retry → False; `smart_next_retry_time()` neu; `reboot_cinemas` statt `cinemas` in Plan/Due/Summary
- `cinema_reboot/config.py` — `short_retry_interval_minutes`, `short_retry_threshold_minutes` neu; `"pending"` als Typ; `reboot_cinemas`-Property; `_apply_overrides()` lädt cinema_overrides.yaml
- `cinema_reboot/reboot_engine.py` — `_process_outcome()` + `run()`: nutzen `smart_next_retry_time()`
- `cinema_projector/lamp_config.py` — `projectors`-Filter schließt `type: "pending"` aus; `_apply_overrides()` analog
- `cinema_overrides.yaml` — neu: kino06/07 auf `type: "pending"` ohne config.yaml-Änderung
- `main.py` — Einzelinstanz-Lock (TCP-Socket Port 47392, nur im Dauerbetrieb); `reboot_cinemas` in 4 Stellen (die frühere Freigabe vor `os.execv()` entfiel mit dem Wechsel auf `sys.exit(0)`)
- `CLAUDE.md` — aktualisiert (Workflows, Sprach- und Kommunikationsregeln ergänzt)
- `CONTEXT.md` — diese Datei
- `GRAPH.md` — neu: token-effiziente Wissensbasis (Mermaid-Diagramme)
- `watchdog_cinema.py` — neu: Watchdog-Prozess (TCP-Check + Telegram-Alarm)
- `start_watchdog_hidden.vbs` — neu: Starter für Watchdog ohne CMD-Fenster
- `cinema_reboot/updater.py` — `_find_git()` neu: explizite Suche nach git.exe für NSSM-Kompatibilität
- `config.yaml.example` — Kino 06/07 als Beispiel mit `type: "pending"`

## Doppelinstanz-Problem – vollständige Analyse (ungeklärt)

### Symptom
Ein einziger Klick auf `start_hidden.vbs` erzeugt stets **2 Python-Instanzen** (`python main.py`). Mehrere weitere Klicks auf die VBS erzeugen keine weiteren Instanzen — der Lock funktioniert also für manuelle Doppelklicks, aber nicht beim allerersten Start.

### Beobachtungen (wmic-Ausgaben in dieser Session)
- Vor Start: nur DCP Automatisierung (PID 5944) — kein Server-Neustart
- Nach 1× VBS-Klick: immer 2× `python main.py` (wechselnde PIDs)
- Nach 4–5 weiteren Klicks: keine neuen Instanzen hinzugekommen → Lock verhindert extra Starts korrekt
- `taskkill` auf die alten PIDs: mehrfach "nicht gefunden" → Prozesse hatten sich selbst neu gestartet (via Auto-Updater `os.execv()`) bevor der Benutzer killen konnte

### Was überprüft und ausgeschlossen wurde
- **Windows Autostart-Ordner** (`C:\Users\Projektion\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Startup`): kein Eintrag für Server-Neustart (nur OneNote, VirtualBox, Signiant App)
- **Task Scheduler** (`schtasks /query /fo LIST | findstr /i "neustart"`): kein Ergebnis — kein geplanter Task
- **`start_hidden.vbs` Inhalt geprüft**: enthält nur einen einzigen `objShell.Run`-Aufruf mit `0, False` → startet genau einen cmd-Prozess, kein Doppelstart durch VBS selbst
- **VBS startet nicht doppelt**: Inhalt ist eindeutig — `cmd /c cd /d "..." && venv\Scripts\activate.bat && python main.py`

### Alle drei Lock-Ansätze und warum sie scheiterten

**Versuch 1 — `msvcrt.locking()` (Datei-Byte-Lock, Windows)**
- Lock-Datei `cinema_reboot.lock`, Byte-Range-Lock auf Byte 0
- Problem: `msvcrt.locking()` sperrt nur eine Byte-Region innerhalb einer Datei. Bei `os.execv()` erbt der neue Prozess den Datei-Handle → neuer Prozess kann dieselbe Byte-Region erneut sperren (selber Prozess-Stammbaum, kein echtes Cross-Process-Lock)
- Ergebnis: scheitert bei os.execv()-Neustarts

**Versuch 2 — Windows Named Mutex via ctypes (Commit 510dfb3)**
- `ctypes.windll.kernel32.CreateMutexW(None, True, "Global\\CinemaRebootSingleInstance")`
- Lock-Check auf frühestmöglichen Zeitpunkt verschoben (direkt nach `parser.parse_args()`)
- Problem: `ctypes.windll.kernel32.GetLastError()` ist unzuverlässig — Python-interne Aufrufe zwischen `CreateMutexW` und `GetLastError` können den Windows-Fehlerwert (183 = ERROR_ALREADY_EXISTS) überschreiben. Folge: zweite Instanz sieht fälschlicherweise `last_err = 0` statt `183` → denkt sie ist die erste Instanz → läuft weiter
- Ergebnis: beide Instanzen denken sie halten den Mutex → beide laufen

**Versuch 3 — TCP-Socket auf 127.0.0.1:47392 (Commit 7ce4bc5)**
- `socket.bind(("127.0.0.1", 47392))` — atomar, kein ctypes, kein GetLastError-Problem
- `_release_single_instance_lock()` explizit vor jedem `os.execv()`-Aufruf → neuer Prozess kann Port sofort übernehmen
- Ergebnis: noch immer 2 Instanzen — Root Cause liegt tiefer (vor oder außerhalb des Lock-Checks)

### Wahrscheinlichster Root Cause (Theorie, nicht bewiesen)
Wenn bereits 2 Instanzen laufen (aus einem früheren Start) und beide den Auto-Updater aktiv haben:
1. Beide Instanzen erkennen einen neuen Git-Commit
2. Beide rufen `_release_single_instance_lock()` auf (geben Port frei) und dann `os.execv()` auf
3. Beide starten jeweils einen neuen Prozess — fast gleichzeitig
4. Beide neuen Prozesse versuchen `socket.bind(47392)` — weil sie so dicht beieinander starten, könnte es sein, dass Prozess A noch nicht vollständig beendet ist wenn Prozess B' den Port prüft und dann beide die Bindung schaffen (unwahrscheinlich, aber möglich bei sehr schneller CPU)

**Warum aber entstehen die ersten 2 aus 1 VBS-Klick?** — Das ist die eigentliche unbeantwortete Frage. Ohne direkten Windows-Zugriff und Process Monitor nicht lösbar.

### Was für die nächste Session gebraucht wird
- **Sysinternals Process Monitor** (<https://learn.microsoft.com/sysinternals/downloads/procmon>) auf dem Windows-PC ausführen, Filter auf `python.exe`, dann VBS klicken → zeigt genau welcher Eltern-Prozess `python main.py` ein zweites Mal startet und zu welcher Zeit
- Alternativ: `wmic process where "name='python.exe'" get ProcessId,ParentProcessId,CommandLine` — zeigt den Eltern-Prozess (ParentProcessId) beider Instanzen → klärt ob VBS, cmd, oder Auto-Updater der Auslöser ist

### Gefahr bei 2 gleichzeitigen Instanzen
- **Doppel-Reboot**: Race-Condition-Fenster ~1s — beide Instanzen prüfen `is_due()` bevor eine `in_progress` setzt → beide starten Reboot desselben Kinos
- **Telegram-Split**: Nachrichten gehen zufällig an Instanz A oder B → Menüs und Antworten inkonsistent
- **`state.json`-Konflikte**: Kein Cross-Process-Lock → simultane Schreibvorgänge möglich

## Versuch 4 – os.execv() → sys.exit(0) (09.05.2026)

**Theorie**: Wenn `os.execv()` auf Windows einen neuen Prozess startet UND gleichzeitig NSSM den sterbenden Prozess neu startet, entstehen 2 Instanzen aus dem Update-Zyklus. Mit `sys.exit(0)` startet NSSM genau einmal — kein zweiter Prozess durch `os.execv()` möglich.

**Ergebnis**: Fehlgeschlagen — kein NSSM vorhanden, VBS startet das Programm nicht neu. Nach `sys.exit(0)` läuft kein Programm mehr.

## Versuch 5 – subprocess.Popen (DETACHED + NEWGRP) + os._exit(0) (09.05.2026)

**Theorie**: `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP` + `DEVNULL`-Redirects + `os._exit(0)` statt `os.execv()`. VBS direkt auf `venv\Scripts\python.exe` (kein cmd.exe).

**Ergebnis**: Noch immer 2 Instanzen sichtbar (wmic). Fehlendes `CREATE_BREAKAWAY_FROM_JOB` und falscher Platz des Restart-Codes im `finally`-Block.

## Versuch 6 – CREATE_BREAKAWAY_FROM_JOB + finally-Block-Timing (09.05.2026)

**Root Causes (aus Online-Recherche bestätigt)**:

1. **`CREATE_BREAKAWAY_FROM_JOB` fehlte**: Windows setzt Prozesse automatisch in Job-Objekte (WScript.Shell oder Windows-Session-Management). Ohne dieses Flag wird der Kindprozess in dasselbe Job-Objekt eingetragen — er ist nicht wirklich unabhängig. Hinzugefügt in beiden Popen-Aufrufen.

2. **`finally`-Block verzögert den Kill**: Das `if app_state.update_available:` stand NACH dem `finally:`-Block. Der `finally:`-Block rief `controller.stop()` auf (Telegram-Thread mit `join(timeout=5)`) → bis zu 5 Sekunden Verzögerung. Während dieser Zeit liefen BEIDE Instanzen gleichzeitig. Fix: Update-Restart-Block an den ANFANG des `finally:`-Blocks verschoben; `os._exit(0)` im Update-Fall vor Cleanup.

3. **`time.sleep(1)` unnötig**: Ein Listening-Socket gibt seinen Port bei `close()` sofort frei (kein TCP TIME_WAIT). Entfernt.

**Änderungen in `main.py`**:
- Startup-Update-Check (ca. Zeile 542–557): `time.sleep(1)` entfernt, `CREATE_BREAKAWAY_FROM_JOB` ergänzt
- `try/finally`-Block (ca. Zeile 590–617): `if app_state.update_available:` an Anfang des `finally:`-Blocks verschoben (BEVOR cleanup), `time.sleep(1)` entfernt, `CREATE_BREAKAWAY_FROM_JOB` ergänzt

## Offene Probleme

- **Doppelinstanz-Problem (sehr wahrscheinlich kein Problem)**: Zwei Prozesse pro Dienst sind vermutlich der venv-Starter plus Interpreter. Bestätigung steht aus (siehe Stand 28.11.2026).
- **Kein automatisches Test-Framework**: Alle Tests erfolgen manuell via `--dry-run` und `--status`.

## Nächster Schritt

- Programmpfade der Python-Prozesse als Administrator lesen (Befehl in CLAUDE.md), um die Doppelinstanz-Frage zu schließen.
- Kino-08-Pre-Check bei laufendem Film prüfen (Konsolenabfrage im Browser, siehe Chat) und mögliche Lampen-Zeile des IMS3000-Dashboards als zusätzliche Sperre bewerten.
- Danach: Christie-Laser-Projektoren recherchieren und eine Zustandsüberwachung mit Telegram-Alarm planen.
- Falls Telegram wieder nicht reagiert: Logs in `logs/` prüfen, auf Exception-Muster im `_run_loop` achten.
