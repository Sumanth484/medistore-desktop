"""Time-ordered UUID version 7 keys (RFC 9562) for all primary keys."""

from __future__ import annotations

import os
import time
import uuid

_MAX_UUID48 = (1 << 48) - 1
_RAND_A_MASK = 0x0FFF
_RAND_B_MASK = (1 << 62) - 1


def new_uuid7() -> uuid.UUID:
    """Return a new UUID version 7 with a millisecond timestamp prefix."""
    timestamp_ms = (time.time_ns() // 1_000_000) & _MAX_UUID48
    rand_a = int.from_bytes(os.urandom(2), "big") & _RAND_A_MASK
    rand_b = int.from_bytes(os.urandom(8), "big") & _RAND_B_MASK
    value = (timestamp_ms << 80) | (0x7 << 76) | (rand_a << 64) | (0x2 << 62) | rand_b
    return uuid.UUID(int=value)


def uuid7_timestamp_ms(value: uuid.UUID) -> int:
    """Return the millisecond timestamp embedded in a UUID version 7."""
    if value.version != 7:
        raise ValueError("Not a UUID version 7 value.")
    return value.int >> 80
