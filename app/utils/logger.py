"""Structured action logging + a standard Python logger.

Two things live here:

1. `get_logger()` - a normal rotating-file Python logger for
   debug/info/warning/error trace output (logs/app.log).
2. `log_action()` - a structured JSON-lines audit trail of every
   discovery/analysis/application action (logs/actions.log), per the
   project's logging requirements: timestamp, provider, company, job
   title, action, result, error. Never passwords, tokens, cookies or API
   keys.
"""
from __future__ import annotations

import json
import logging
import logging.handlers
from datetime import datetime, timezone
from typing import Any, Optional

from app.utils.paths import ACTIONS_LOG_PATH as ACTIONS_LOG
from app.utils.paths import APP_LOG_PATH as APP_LOG
from app.utils.paths import LOGS_DIR as LOG_DIR

_SENSITIVE_KEYS = {"password", "token", "cookie", "cookies", "api_key", "apikey", "secret", "authorization"}

_logger: Optional[logging.Logger] = None


def get_logger(name: str = "us_job_agent") -> logging.Logger:
    global _logger
    if _logger is not None:
        return _logger

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        handler = logging.handlers.RotatingFileHandler(
            APP_LOG, maxBytes=2_000_000, backupCount=3, encoding="utf-8"
        )
        formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
        handler.setFormatter(formatter)
        logger.addHandler(handler)

        console = logging.StreamHandler()
        console.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
        console.setLevel(logging.WARNING)
        logger.addHandler(console)

    _logger = logger
    return logger


def _scrub(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: ("***REDACTED***" if k.lower() in _SENSITIVE_KEYS else _scrub(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    return value


def log_action(
    provider: str = "",
    company: str = "",
    job_title: str = "",
    action: str = "",
    result: str = "",
    error: str = "",
    **extra: Any,
) -> None:
    """Append one structured entry to logs/actions.log (JSON lines)."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "provider": provider,
        "company": company,
        "job_title": job_title,
        "action": action,
        "result": result,
        "error": error,
    }
    if extra:
        entry.update(_scrub(extra))

    with open(ACTIONS_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
