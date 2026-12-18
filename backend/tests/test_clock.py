from datetime import UTC, datetime, timedelta, timezone

from app.common.clock import to_utc, utc_now


def test_utc_now_is_timezone_aware_utc() -> None:
    now = utc_now()
    assert now.tzinfo == UTC
    assert now.utcoffset() == timedelta(0)
    assert abs((datetime.now(UTC) - now).total_seconds()) < 2


def test_to_utc_treats_naive_as_utc() -> None:
    naive = datetime(2026, 12, 18, 10, 30)
    result = to_utc(naive)
    assert result.tzinfo == UTC
    assert result == datetime(2026, 12, 18, 10, 30, tzinfo=UTC)


def test_to_utc_converts_other_timezones() -> None:
    india = timezone(timedelta(hours=5, minutes=30))
    value = datetime(2026, 12, 18, 16, 0, tzinfo=india)
    result = to_utc(value)
    assert result == datetime(2026, 12, 18, 10, 30, tzinfo=UTC)
    assert result.tzinfo == UTC
