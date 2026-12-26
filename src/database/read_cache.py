"""Session-local read-only query memoization to eliminate redundant remote DB round-trips.

Only active inside an explicit ``with read_cache_scope(db):`` block during read-only
requests (e.g. dashboard overview, health report, forecast scenarios, AI context).
Outside that scope, every repository executes directly against the database.
"""

from __future__ import annotations

from collections.abc import Callable, Generator
from contextlib import contextmanager
from typing import Any, TypeVar

from sqlalchemy.orm import Session

T = TypeVar("T")
_CACHE_KEY = "_cfiq_read_cache"


@contextmanager
def read_cache_scope(db: Session) -> Generator[None, None, None]:
    """Enable memoization on ``db.info`` for the duration of a read-only block."""
    prev = db.info.get(_CACHE_KEY)
    if prev is None:
        db.info[_CACHE_KEY] = {}
        try:
            yield
        finally:
            db.info.pop(_CACHE_KEY, None)
    else:
        yield


def cached_read(db: Session, key: tuple[Any, ...], loader: Callable[[], T]) -> T:
    """Return memoized value when inside ``read_cache_scope(db)``, else run ``loader()``."""
    cache = db.info.get(_CACHE_KEY)
    if cache is None:
        return loader()
    if key in cache:
        return cache[key]
    value = loader()
    cache[key] = value
    return value
