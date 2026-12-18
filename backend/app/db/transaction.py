"""Immediate write transactions for SQLite.

The single writer lock is taken at BEGIN IMMEDIATE so two writers wait instead
of failing or reading a stale audit chain head.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import text
from sqlalchemy.orm import Session


@contextmanager
def immediate_transaction(session: Session) -> Iterator[Session]:
    """Start BEGIN IMMEDIATE, yield the session, commit on success or roll back on error."""
    session.execute(text("BEGIN IMMEDIATE"))
    try:
        yield session
    except BaseException:
        session.rollback()
        raise
    else:
        session.commit()
