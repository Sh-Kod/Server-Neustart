# Cinema Server Reboot

Automatisches Reboot-Tool für Kinoprojektions-Server (Doremi/GDC). Startet jeden Donnerstag zwischen 05:00–12:00 Uhr alle konfigurierten Kino-Server neu, sofern keine Vorstellung läuft. Steuerung und Statusüberwachung per Telegram-Bot.

**Tech Stack:** Python 3, YAML, Telegram Bot API, SNMP, NSSM (Windows-Dienst)

## WHAT — Dateien & Ordner

```
main.py
config.yaml.example          ← niemals config.yaml committen!
cinema_reboot/
  state_manager.py
  reboot_engine.py
  scheduler.py
  telegram_controller.py
  telegram_sender.py
  app_state.py
  config.py
  updater.py
  dialog_manager.py
cinema_projector/
  lamp_controller.py
  lamp_monitor.py
  health_monitor.py
  lamp_config.py
```

## WHY — Architekturentscheidungen

- **Zwei Telegram-Dialog-Systeme**: `_lamp_dlg` (dict pro Chat, Lampe/Health/Programm) und `_dm` (DialogManager global, Reboot-Untermenüs). Beide müssen beim Cancel/Reset zurückgesetzt werden.
- **State-Persistenz**: `state_manager.py` schreibt nach jeder Änderung in `state.json`. Alle Methoden sind Lock-geschützt (nur innerhalb eines Prozesses — kein Cross-Process-Lock).
- **Status-Lifecycle**: `idle` → `in_progress` → `success` / `error` / `blocked_*` / `offline` / `ui_unclear`. `reset_for_new_day()` setzt täglich zurück — schützt laufende Prozesse desselben Tages via `last_attempt_at[:10] == today`.
- **Betrieb**: Windows-Dienste `CinemaReboot` und `CinemaWatchdog` über NSSM, Konto `LocalSystem`, `AppExit` = Restart. Der Projektordner gehört dem Benutzer `Projektion`.
- **Auto-Updater**: Background-Thread prüft alle 30s per `git fetch` auf neue Commits des ausgecheckten Zweigs (PC läuft auf `main`). Bei Update → `git pull` → `app_state.signal_update()` → `sys.exit(0)` → NSSM startet den Dienst neu. Fehler (z.B. Git-Besitzerkonflikt) werden als WARNING geloggt und nach 10 Fehlschlägen in Folge per Telegram gemeldet.
- **Einzelinstanz-Lock**: TCP-Socket-Bindung auf `127.0.0.1:47392`, nur im Dauerbetrieb (`is_daemon`). Mit `sys.exit(0)` + NSSM-Neustart ist kein explizites Freigeben mehr nötig, weil der alte Prozess vorher endet.
- **Logs**: `logs/cinema_reboot.log` (ab INFO, DEBUG nur mit `--verbose`, 21 Tage) und `logs/cinema_events.log` (Warnungen/Fehler plus Reboot-, Update- und Lampen-Meldungen, 365 Tage). Der Telegram-Token wird in beiden maskiert (`***TOKEN***`).
- **Kino 06, 07, 10**: Christie-Laser-Projektoren mit eingebautem Server. Kein Schutz gegen Neustart während Vorstellung oder Ingest → bleiben aus Neustart, Lampenprüfung und Health-Monitor. Kino 06/07 dauerhaft, Kino 10 nur bis ca. Januar 2027 (Leihgerät, danach wieder Barco + Doremi). Umsetzung über `cinema_overrides.yaml` (Stand 28.11.2026: 06, 07 und 10 eingetragen). Für Kino 10 im Januar 2027 nur diesen Eintrag löschen und in `config.yaml` prüfen, ob `enabled` wieder `true` ist. Gesperrte Kinos fehlen auch im Telegram-Menü „Sofort-Reboot" und in „Projektor steuern"; weder Lampe/Laser noch Douser lassen sich dort schalten.
- **Adaptives Retry-Intervall**: `scheduler.smart_next_retry_time()` — 60 Min normal, 15 Min in der letzten Stunde des Wartungsfensters. Konfigurierbar via `short_retry_interval_minutes` / `short_retry_threshold_minutes`.
- **Pending-Runs**: `app_state.request_run(cinema_id)` → nächster Loop-Zyklus verarbeitet via `engine.run()` ohne weitere Checks.
- **Parallelisierung**: Optional via `parallel_reboot: true` in config; nutzt `engine.run_parallel()`.

### Doppelinstanz — Stand 28.11.2026 (sehr wahrscheinlich kein Problem)

Früher zeigten 2 Python-Prozesse pro Start eine Doppelinstanz an. Auf dem PC zeigt jeder Dienst genau eine Kette `nssm → pythonw → pythonw`, und nur ein Prozess hält den Port 47392. Das passt zum venv-Starter unter Windows, der den eigentlichen Interpreter als Kindprozess startet. **Noch nicht belegt**, weil die Programmpfade nur mit Administratorrechten lesbar sind:
```
Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" | Select ProcessId,ParentProcessId,ExecutablePath,CommandLine | Format-List
```
Wäre der Elternprozess `venv\Scripts\pythonw.exe` und das Kind das Basis-Python, ist es bestätigt.

Alte Ansätze, die nicht funktionierten (nicht wiederholen): `msvcrt.locking()` (Handle wird bei `os.execv()` vererbt), Named Mutex per ctypes (`GetLastError()` unzuverlässig). Der TCP-Socket auf 47392 blieb. `os.execv()` und `Popen`+`os._exit()` wurden durch `sys.exit(0)` + NSSM ersetzt.

## HOW — Befehle & Workflows

```bash
pip install -r requirements.txt

python main.py                        # normaler Start
python main.py --status               # Status aller Kinos (kein Reboot)
python main.py --run kino01           # Einzelnes Kino sofort neu starten
python main.py --dry-run              # navigiert, sendet keinen echten Reboot-Befehl
python main.py --test-projector kino01
python main.py --test-lamps
```

Kein automatisches Test-Framework — Tests manuell via `--dry-run` und `--status`.

**Bug fixen:** `--status` → Logs in `logs/` prüfen → Fix → `--dry-run` → Commit auf Feature-Branch

**Kino-Status zurücksetzen:** `state.json` direkt editieren (Pfad in config.yaml unter `state_file`) oder Eintrag löschen → nächster Start legt ihn als `idle` an.

**Neues Kino:** `config.yaml` → `cinemas` → neue Einträge mit `id`, `name`, `ip`, optional `projector_ip`, `projector_type`, `enabled`.

**Telegram-Bot reagiert nicht:** Neustart → Logs prüfen → sicherstellen dass `_run_loop`-Exception-Handler per-Update greift.

**Git pull schlägt fehl (Permission denied auf `.git/FETCH_HEAD`):**
```
takeown /f ".git" /r /d j
icacls ".git" /grant "Projektion:(OI)(CI)F" /T
```

**Updater zieht nicht mehr** (Telegram-Alarm „Auto-Updater defekt" oder WARNING im Log): Der Dienst läuft als `LocalSystem`, der Ordner gehört `Projektion` → Git meldet „dubious ownership". Einmalig in einer PowerShell als Administrator, auch nach jedem `takeown` auf `.git`:
```
git config --system --add safe.directory C:/Users/Projektion/Server-Neustart
Restart-Service CinemaReboot
```
Diesen Fehler gab es vom 13.05. bis 28.11.2026; der PC lief dadurch 6 Commits hinter `main`.

## Regeln

- Alle state-mutierenden Methoden in `StateManager` immer mit `self._lock` absichern.
- `_save()` nur mit bereits gehaltenem Lock aufrufen; `_get_cinema()` niemals außerhalb des Locks.
- Exception-Handler in `_run_loop` immer per-Update (nicht per-Batch) — sonst fallen ganze Batches aus.
- Beim Cancel im Telegram-Handler immer BEIDE Dialog-Systeme zurücksetzen: `_ld_reset(chat_id)` UND `_dm.reset()`.
- Neustart nach Update immer über `sys.exit(0)` und den Dienstmanager, nie über `os.execv()` oder einen selbst gestarteten Prozess.
- Tokens, Passwörter und Chat-IDs nie ins Log schreiben; Telegram-URLs enthalten den Token (Masken-Formatter in `logger_setup.py` nicht umgehen).
- Keine Kommentare die das WAS erklären — nur das WARUM wenn nicht offensichtlich.
- `config.yaml` niemals committen (enthält Passwörter/IPs).
