"""Auto-Update via Git.

Zwei Modi:
  1. check_and_update()         – einmaliger Check beim Programmstart
  2. start_background_updater() – Hintergrund-Thread, prüft alle 30 Sek.
                                   Bei Update: zieht Code + signalisiert Neustart
"""
import html
import logging
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from cinema_reboot.app_state import AppState

logger = logging.getLogger(__name__)

_BASE_DIR = Path(__file__).resolve().parent.parent
UPDATE_INTERVAL_SECONDS = 30

# NSSM-Dienste haben keinen vollen PATH – git explizit suchen
def _find_git() -> str:
    for candidate in [
        r"C:\Program Files\Git\cmd\git.exe",
        r"C:\Program Files (x86)\Git\cmd\git.exe",
    ]:
        if Path(candidate).exists():
            return candidate
    return "git"  # Fallback wenn git im PATH ist

_GIT_EXE = _find_git()

# Fehlschläge in Folge, ab denen ein Alarm rausgeht (30 s Intervall → 5 Minuten)
_ALERT_AFTER_FAILURES = 10

# Letzte Git-Fehlermeldung, damit Aufrufer sie loggen können (z.B. "dubious ownership")
_last_git_error = ""


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [_GIT_EXE, *args],
        capture_output=True,
        text=True,
        cwd=str(_BASE_DIR),
    )


def _remember_error(result: subprocess.CompletedProcess) -> None:
    global _last_git_error
    _last_git_error = (result.stderr or result.stdout or "").strip() or f"Exit-Code {result.returncode}"


def _git_available() -> bool:
    try:
        return _git("--version").returncode == 0
    except OSError as exc:
        global _last_git_error
        _last_git_error = str(exc)
        return False


def _current_branch() -> str | None:
    result = _git("rev-parse", "--abbrev-ref", "HEAD")
    if result.returncode != 0:
        _remember_error(result)
        return None
    return result.stdout.strip()


def _fetch_and_count(branch: str) -> int:
    """Gibt Anzahl neuer Commits im Remote zurück, -1 bei Fehler."""
    result = _git("fetch", "origin", branch)
    if result.returncode != 0:
        _remember_error(result)
        return -1
    result = _git("rev-list", "HEAD..FETCH_HEAD", "--count")
    if result.returncode != 0:
        _remember_error(result)
        return -1
    try:
        return int(result.stdout.strip())
    except ValueError:
        return -1


def _apply_update(branch: str) -> bool:
    """Zieht den neuen Code und aktualisiert Abhängigkeiten. Gibt True zurück bei Erfolg."""
    req_file = _BASE_DIR / "requirements.txt"
    req_before = req_file.read_text(encoding="utf-8") if req_file.exists() else ""

    result = _git("pull", "origin", branch)
    if result.returncode != 0:
        logger.error(f"Git pull fehlgeschlagen: {result.stderr.strip()}")
        return False

    logger.info("Code aktualisiert.")

    req_after = req_file.read_text(encoding="utf-8") if req_file.exists() else ""
    if req_after != req_before:
        logger.info("requirements.txt geändert – installiere neue Abhängigkeiten...")
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", "--quiet", "--upgrade", "-r", "requirements.txt"],
            capture_output=True,
            text=True,
            cwd=str(_BASE_DIR),
        )
        if result.returncode != 0:
            logger.warning(f"pip install fehlgeschlagen: {result.stderr.strip()}")
        else:
            logger.info("Abhängigkeiten aktualisiert.")

    return True


def check_and_update() -> bool:
    """Einmaliger Update-Check beim Programmstart.

    Returns:
        True  – ein Neustart ist nötig (wurde aktualisiert)
        False – kein Update oder Git nicht verfügbar
    """
    if not _git_available():
        logger.warning(f"Git nicht gefunden – Auto-Update übersprungen: {_last_git_error}")
        return False

    branch = _current_branch()
    if branch is None:
        logger.warning(f"Git-Zweig nicht lesbar – Auto-Update übersprungen: {_last_git_error}")
        return False

    logger.info(f"Prüfe auf Updates (Branch: {branch})...")

    count = _fetch_and_count(branch)
    if count <= 0:
        if count == 0:
            logger.info("Kein Update verfügbar.")
        else:
            logger.warning(f"Update-Check fehlgeschlagen: {_last_git_error}")
        return False

    logger.info(f"Update gefunden: {count} neuer Commit(s) – wird installiert...")
    if _apply_update(branch):
        logger.info("Update abgeschlossen – Neustart...")
        return True

    return False


def _send_alert(alert_fn, text: str) -> None:
    if not alert_fn:
        return
    try:
        alert_fn(f"⚠️ <b>Auto-Updater defekt</b>\n{html.escape(text)}")
    except Exception as exc:
        logger.warning(f"Updater-Alarm fehlgeschlagen: {exc}")


def start_background_updater(app_state: "AppState", notify_fn=None, alert_fn=None) -> None:
    """Startet einen Daemon-Thread, der alle 30 Sekunden auf Updates prüft.

    Bei einem gefundenen Update wird der Code gezogen und app_state.signal_update()
    aufgerufen – das beendet die Hauptschleife, woraufhin der Dienstmanager (NSSM)
    das Programm neu startet.

    notify_fn: optionale Funktion die vor dem Neustart aufgerufen wird (z.B. Telegram-Nachricht)
    alert_fn:  optionale Funktion für Alarme, wenn der Updater nicht arbeiten kann
    """
    if not _git_available():
        message = f"Git nicht gefunden: {_last_git_error}"
        logger.warning(f"{message} – Hintergrund-Updater deaktiviert.")
        _send_alert(alert_fn, message)
        return

    branch = _current_branch()
    if branch is None:
        message = f"Git-Zweig nicht lesbar: {_last_git_error}"
        logger.warning(f"{message} – Hintergrund-Updater deaktiviert.")
        _send_alert(alert_fn, message)
        return

    def _loop() -> None:
        logger.info(f"Hintergrund-Updater gestartet (alle {UPDATE_INTERVAL_SECONDS}s, Branch: {branch}).")
        failures = 0
        while not app_state.shutdown_requested:
            time.sleep(UPDATE_INTERVAL_SECONDS)
            if app_state.shutdown_requested:
                break
            try:
                count = _fetch_and_count(branch)
                failed = count < 0
                if count > 0:
                    logger.info(f"Hintergrund-Update: {count} neuer Commit(s) gefunden – installiere...")
                    if _apply_update(branch):
                        logger.info("Hintergrund-Update abgeschlossen – signalisiere Neustart.")
                        if notify_fn:
                            try:
                                notify_fn(count)
                            except Exception as e:
                                logger.warning(f"Update-Benachrichtigung fehlgeschlagen: {e}")
                        app_state.signal_update()
                        break
                    failed = True
                elif count == 0:
                    logger.debug("Hintergrund-Update: kein neuer Commit.")

                if failed:
                    failures += 1
                    if failures == 1:
                        logger.warning(f"Hintergrund-Update fehlgeschlagen: {_last_git_error}")
                    if failures == _ALERT_AFTER_FAILURES:
                        _send_alert(alert_fn, f"{failures} Fehlschläge in Folge: {_last_git_error}")
                elif failures:
                    logger.info(f"Hintergrund-Updater funktioniert wieder (nach {failures} Fehlschlägen).")
                    failures = 0
            except Exception as exc:
                logger.warning(f"Hintergrund-Updater Fehler: {exc}")

    thread = threading.Thread(target=_loop, name="bg-updater", daemon=True)
    thread.start()
