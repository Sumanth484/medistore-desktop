"""Rotating file logging for the backend.

Logs go to ``<data_dir>/logs/medistore.log`` and rotate by size. A filter
masks phone numbers and email addresses so personal data does not reach the
log files. Never log customer names, addresses, prescriptions or health data.
"""

from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.config import Settings
from app.db.permissions import restrict_to_current_user

LOGGER_NAME = "medistore"
LOG_DIR_NAME = "logs"
LOG_FILE_NAME = "medistore.log"
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
HANDLER_NAME = "medistore-file"

_EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE_PATTERN = re.compile(r"(?<![\w+-])\+?\d[\d ()-]{8,}\d(?![\w-])")
_MIN_PHONE_DIGITS = 10
_MAX_PHONE_DIGITS = 13


def mask_personal_data(text: str) -> str:
    """Replace email addresses and phone numbers in text with a marker."""
    masked = _EMAIL_PATTERN.sub("[redacted-email]", text)
    return _PHONE_PATTERN.sub(_mask_phone_match, masked)


def _mask_phone_match(match: re.Match[str]) -> str:
    digits = sum(character.isdigit() for character in match.group(0))
    if _MIN_PHONE_DIGITS <= digits <= _MAX_PHONE_DIGITS:
        return "[redacted-phone]"
    return match.group(0)


def _mask_arg(value: object) -> object:
    if isinstance(value, str):
        return mask_personal_data(value)
    return value


class PersonalDataFilter(logging.Filter):
    """Mask phone numbers and email addresses in log messages and arguments."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = mask_personal_data(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(_mask_arg(arg) for arg in record.args)
        elif isinstance(record.args, dict):
            record.args = {key: _mask_arg(value) for key, value in record.args.items()}
        return True


def configure_logging(settings: Settings) -> Path:
    """Attach one rotating file handler to the medistore logger. Returns the log path."""
    data_dir = settings.data_dir
    data_dir.mkdir(parents=True, exist_ok=True)
    restrict_to_current_user(data_dir)
    log_dir = data_dir / LOG_DIR_NAME
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / LOG_FILE_NAME

    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(settings.log_level.upper())
    logger.propagate = False
    for existing in list(logger.handlers):
        if existing.get_name() == HANDLER_NAME:
            logger.removeHandler(existing)
            existing.close()

    handler = RotatingFileHandler(
        log_path,
        maxBytes=settings.log_max_bytes,
        backupCount=settings.log_backup_count,
        encoding="utf-8",
    )
    handler.set_name(HANDLER_NAME)
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    handler.addFilter(PersonalDataFilter())
    logger.addHandler(handler)
    return log_path
