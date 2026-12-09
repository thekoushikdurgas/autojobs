"""Lightweight in-process TTL cache with in-flight request deduplication."""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

T = TypeVar("T")

_MISSING = object()


class TTLCache:
    """Bounded LRU+TTL in-memory cache for hot read endpoints."""

    def __init__(self, maxsize: int = 512) -> None:
        self._maxsize = max(16, int(maxsize))
        self._store: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self._inflight: dict[str, asyncio.Future[Any]] = {}

    def get(self, key: str) -> Any:
        entry = self._store.get(key)
        if entry is None:
            return _MISSING
        expires_at, value = entry
        if time.monotonic() >= expires_at:
            self._store.pop(key, None)
            return _MISSING
        self._store.move_to_end(key)
        return value

    def set(self, key: str, value: Any, ttl: float = 15.0) -> None:
        if ttl <= 0:
            return
        expires_at = time.monotonic() + float(ttl)
        self._store[key] = (expires_at, value)
        self._store.move_to_end(key)
        while len(self._store) > self._maxsize:
            self._store.popitem(last=False)

    def invalidate(self, key: str) -> None:
        self._store.pop(key, None)

    def invalidate_prefix(self, prefix: str) -> None:
        keys = [k for k in self._store if k.startswith(prefix)]
        for k in keys:
            self._store.pop(k, None)

    def clear(self) -> None:
        self._store.clear()
        self._inflight.clear()

    async def get_or_load(
        self,
        key: str,
        ttl: float,
        loader: Callable[[], Awaitable[T]],
    ) -> T:
        hit = self.get(key)
        if hit is not _MISSING:
            return hit  # type: ignore[return-value]

        existing = self._inflight.get(key)
        if existing is not None:
            return await asyncio.shield(existing)  # type: ignore[no-any-return]

        loop = asyncio.get_running_loop()
        fut: asyncio.Future[Any] = loop.create_future()
        self._inflight[key] = fut
        try:
            value = await loader()
            self.set(key, value, ttl=ttl)
            if not fut.done():
                fut.set_result(value)
            return value
        except BaseException as exc:
            if not fut.done():
                fut.set_exception(exc)
            raise
        finally:
            self._inflight.pop(key, None)


api_cache = TTLCache(maxsize=512)
