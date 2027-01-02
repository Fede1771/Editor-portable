"""Logging estructurado JSONL con respeto estricto al modo privado."""
from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys
import threading

_LOCK = threading.RLock()
_RING: deque[dict] = deque(maxlen=200)
_INITIALIZED = False
_LOGGER = logging.getLogger("editorpdf")


def _log_dir() -> Path:
    from .settings_store import settings_dir
    return Path(settings_dir()) / "logs"


def setup_logging() -> None:
    """Inicializa logger rotativo (solo fuera de modo privado) y hook global."""
    global _INITIALIZED
    with _LOCK:
        if _INITIALIZED:
            return
        _LOGGER.setLevel(logging.INFO)
        _LOGGER.propagate = False
        try:
            from ..Seguridad.privacy import is_private_mode
            private = is_private_mode()
        except Exception:
            private = False
        if not private:
            try:
                log_dir = _log_dir()
                log_dir.mkdir(parents=True, exist_ok=True)
                handler = RotatingFileHandler(
                    log_dir / "editorpdf.log",
                    maxBytes=1024 * 1024,
                    backupCount=3,
                    encoding="utf-8",
                )
                handler.setFormatter(logging.Formatter("%(message)s"))
                _LOGGER.addHandler(handler)
            except OSError:
                pass
        _INITIALIZED = True


def _sanitize_exception_message(msg: str) -> str:
    """Enmascara rutas locales Windows/UNC para no filtrar nombres de documentos en logs."""
    import re
    cleaned = re.sub(r"[A-Za-z]:\\[^\s'\"]+", "<ruta>", msg)
    cleaned = re.sub(r"\\\\[^\s'\"]+", "<ruta>", cleaned)
    return cleaned[:300]


def log_event(level: str, event: str, **fields) -> dict:
    """Registra un evento JSON estructurado evitando rutas o texto del usuario."""
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "level": level.upper(),
        "event": event,
        **fields,
    }
    try:
        from ..Seguridad.privacy import is_private_mode
        if is_private_mode():
            with _LOCK:
                _RING.append({"ts": entry["ts"], "level": entry["level"], "event": entry["event"]})
            return entry
    except Exception:
        return entry
    with _LOCK:
        _RING.append(entry)
    try:
        line = json.dumps(entry, ensure_ascii=False, default=str)
        lvl = getattr(logging, level.upper(), logging.INFO)
        _LOGGER.log(lvl, line)
    except Exception:
        pass
    return entry


def get_recent_logs() -> list[dict]:
    with _LOCK:
        return list(_RING)


def install_excepthook() -> None:
    previous = sys.excepthook

    def _hook(exc_type, exc_value, exc_tb):
        log_event(
            "error",
            "unhandled_exception",
            exc_type=getattr(exc_type, "__name__", str(exc_type)),
            message=_sanitize_exception_message(str(exc_value)),
            pid=os.getpid(),
        )
        previous(exc_type, exc_value, exc_tb)

    sys.excepthook = _hook
