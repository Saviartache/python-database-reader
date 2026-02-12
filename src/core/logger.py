"""Centralized logger factory — single source for all application logging."""

import logging
from pathlib import Path

from ..config.constants import LOG_FILE_NAME, LOG_FORMAT, LOG_DATE_FORMAT

_initialized = False


def _ensure_handler() -> None:
    global _initialized
    if _initialized:
        return
    _initialized = True

    log_file = Path.home() / LOG_FILE_NAME
    root_logger = logging.getLogger("app")
    root_logger.setLevel(logging.DEBUG)

    if not root_logger.handlers:
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        formatter = logging.Formatter(LOG_FORMAT, datefmt=LOG_DATE_FORMAT)
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)


def get_logger(name: str) -> logging.Logger:
    """Return a named logger under the 'app' namespace."""
    _ensure_handler()
    return logging.getLogger(f"app.{name}")
