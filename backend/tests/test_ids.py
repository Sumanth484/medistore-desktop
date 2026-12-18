import time
import uuid

import pytest

from app.common.ids import new_uuid7, uuid7_timestamp_ms


def test_new_uuid7_has_version_7_and_rfc_variant() -> None:
    value = new_uuid7()
    assert isinstance(value, uuid.UUID)
    assert value.version == 7
    assert value.variant == uuid.RFC_4122


def test_new_uuid7_embeds_current_milliseconds() -> None:
    before_ms = time.time_ns() // 1_000_000
    value = new_uuid7()
    after_ms = time.time_ns() // 1_000_000
    assert before_ms <= uuid7_timestamp_ms(value) <= after_ms


def test_new_uuid7_is_ordered_by_time(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = {"ns": 1_800_000_000_000_000_000}
    monkeypatch.setattr(time, "time_ns", lambda: clock["ns"])
    first = new_uuid7()
    clock["ns"] += 1_000_000
    second = new_uuid7()
    assert second.int > first.int
    assert uuid7_timestamp_ms(second) - uuid7_timestamp_ms(first) == 1


def test_new_uuid7_values_are_unique() -> None:
    values = {new_uuid7() for _ in range(1000)}
    assert len(values) == 1000


def test_uuid7_timestamp_ms_rejects_other_versions() -> None:
    with pytest.raises(ValueError):
        uuid7_timestamp_ms(uuid.uuid4())
