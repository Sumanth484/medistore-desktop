import logging
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.logging_setup import (
    LOGGER_NAME,
    configure_logging,
    mask_personal_data,
)
from app.main import create_app


def _close_handlers() -> None:
    logger = logging.getLogger(LOGGER_NAME)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


def test_mask_personal_data_hides_phone_and_email() -> None:
    assert mask_personal_data("call +91 98765 43210") == "call [redacted-phone]"
    assert mask_personal_data("phone 9876543210") == "phone [redacted-phone]"
    assert mask_personal_data("email asha@example.com") == "email [redacted-email]"
    assert mask_personal_data("schema revision 0001_initial") == "schema revision 0001_initial"


def test_log_file_is_created_in_data_folder(settings: Settings) -> None:
    try:
        log_path = configure_logging(settings)
        assert log_path == settings.data_dir / "logs" / "medistore.log"
        logging.getLogger("medistore.test").info("invoice saved")
        assert log_path.exists()
        text = log_path.read_text(encoding="utf-8")
        assert "invoice saved" in text
        assert "INFO medistore.test" in text
    finally:
        _close_handlers()


def test_personal_data_is_masked_in_log_file(settings: Settings) -> None:
    try:
        log_path = configure_logging(settings)
        logger = logging.getLogger("medistore.test")
        logger.info("customer phone %s", "9876543210")
        logger.info("email asha@example.com and call +91 91234 56789")
        text = log_path.read_text(encoding="utf-8")
        assert "9876543210" not in text
        assert "asha@example.com" not in text
        assert "91234" not in text
        assert "[redacted-phone]" in text
        assert "[redacted-email]" in text
    finally:
        _close_handlers()


def test_log_files_rotate_by_size(tmp_path: Path) -> None:
    settings = Settings(
        data_dir=tmp_path / "data",
        log_max_bytes=300,
        log_backup_count=2,
    )
    try:
        log_path = configure_logging(settings)
        logger = logging.getLogger("medistore.test")
        for index in range(60):
            logger.info("rotation test line %s with some extra text to fill the file", index)
        assert log_path.exists()
        assert (log_path.parent / "medistore.log.1").exists()
        assert (log_path.parent / "medistore.log.2").exists()
        assert not (log_path.parent / "medistore.log.3").exists()
    finally:
        _close_handlers()


def test_app_startup_writes_to_log_file(settings: Settings) -> None:
    try:
        app = create_app(settings)
        with TestClient(app) as client:
            assert client.get("/health").status_code == 200
        log_path = settings.data_dir / "logs" / "medistore.log"
        text = log_path.read_text(encoding="utf-8")
        assert "Backend starting" in text
        assert "Backend ready" in text
        assert "Backend stopped" in text
    finally:
        _close_handlers()
