"""
Logging-Konfiguration – tägliche rotierende Log-Dateien + Konsole.
"""
import logging
import os
import re
import time
from logging.handlers import TimedRotatingFileHandler

_SCREENSHOT_MAX_AGE_DAYS = 7
_LOG_MAX_AGE_DAYS = 21
_EVENT_LOG_NAME = "cinema_events.log"
_EVENT_LOG_BACKUPS = 365

# Nur diese Quellen schreiben auch INFO in die Ereignis-Datei; sonst stünde dort jeder Klick der Handler.
_EVENT_INFO_SOURCES = (
    "root",
    "__main__",
    "cinema_reboot.reboot_engine",
    "cinema_reboot.updater",
    "cinema_reboot.scheduler",
    "cinema_projector.lamp_checker",
    "cinema_projector.lamp_monitor",
    "cinema_projector.health_monitor",
)

# Der Bot-Token steckt in jeder Telegram-URL und damit auch in Tracebacks von requests.
_TELEGRAM_TOKEN_RE = re.compile(r"\d{6,}:[A-Za-z0-9_-]{30,}")


class _MaskingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return _TELEGRAM_TOKEN_RE.sub("***TOKEN***", super().format(record))


class _EventFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if record.levelno >= logging.WARNING:
            return True
        return record.levelno >= logging.INFO and record.name.startswith(_EVENT_INFO_SOURCES)


def _cleanup_old_files(log_dir: str) -> None:
    """Löscht Screenshots/HTML-Dumps älter als 7 Tage und Log-Dateien älter als 21 Tage."""
    now = time.time()
    screenshot_cutoff = now - _SCREENSHOT_MAX_AGE_DAYS * 86400
    log_cutoff = now - _LOG_MAX_AGE_DAYS * 86400

    for filename in os.listdir(log_dir):
        # Die Ereignis-Datei hat ihre eigene, längere Aufbewahrung über die Rotation.
        if filename.startswith(_EVENT_LOG_NAME):
            continue
        filepath = os.path.join(log_dir, filename)
        if not os.path.isfile(filepath):
            continue
        mtime = os.path.getmtime(filepath)
        ext = os.path.splitext(filename)[1].lower()
        if ext in (".png", ".html") and mtime < screenshot_cutoff:
            try:
                os.remove(filepath)
                logging.getLogger(__name__).debug(f"Gelöscht (>7 Tage): {filename}")
            except OSError:
                pass
        elif ext in (".log",) and mtime < log_cutoff:
            try:
                os.remove(filepath)
                logging.getLogger(__name__).debug(f"Gelöscht (>21 Tage): {filename}")
            except OSError:
                pass


def setup_logging(log_dir: str = "logs", level: int = logging.INFO) -> None:
    """
    Richtet das Logging ein:
      - Konsolen-Output (ab `level`)
      - Tägliche Log-Datei (ab `level`, 21 Tage aufbewahren; DEBUG nur mit --verbose)
      - Ereignis-Datei cinema_events.log: Warnungen, Fehler und die wichtigen INFO-Meldungen
        (Reboot-Ergebnisse, Updates, Lampenchecks), 365 Tage aufbewahren
      - Automatische Bereinigung: Screenshots/HTML nach 7 Tagen, Logs nach 21 Tagen
    """
    os.makedirs(log_dir, exist_ok=True)

    log_file = os.path.join(log_dir, "cinema_reboot.log")
    event_file = os.path.join(log_dir, _EVENT_LOG_NAME)

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)

    # Konsolen-Handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_format = _MaskingFormatter(
        fmt="%(asctime)s [%(levelname)-8s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    console_handler.setFormatter(console_format)

    # Datei-Handler (täglich rotierend, 21 Tage)
    file_handler = TimedRotatingFileHandler(
        filename=log_file,
        when="midnight",
        interval=1,
        backupCount=21,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_format = _MaskingFormatter(
        fmt="%(asctime)s [%(levelname)-8s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler.setFormatter(file_format)

    event_handler = TimedRotatingFileHandler(
        filename=event_file,
        when="midnight",
        interval=1,
        backupCount=_EVENT_LOG_BACKUPS,
        encoding="utf-8",
    )
    event_handler.setLevel(logging.INFO)
    event_handler.addFilter(_EventFilter())
    event_handler.setFormatter(file_format)

    # Playwright-Logs reduzieren (sehr verbose)
    logging.getLogger("playwright").setLevel(logging.WARNING)
    # DEBUG von urllib3 schreibt jede Telegram-Abfrage (alle 30 s) samt URL ins Log.
    logging.getLogger("urllib3").setLevel(logging.WARNING)

    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)
    root_logger.addHandler(event_handler)

    logging.info(f"Logging gestartet. Log-Datei: {log_file}")
    _cleanup_old_files(log_dir)
