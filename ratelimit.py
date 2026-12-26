import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


class RateLimiter:
    """Allow `limit` hits per `window` seconds for each key (kept in memory)."""

    def __init__(self, limit: int, window: int):
        self.limit = limit
        self.window = window
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        with self.lock:
            if len(self.hits) > 10_000:
                self._sweep(now)
            queue = self.hits[key]
            while queue and now - queue[0] > self.window:
                queue.popleft()
            if len(queue) >= self.limit:
                retry = int(self.window - (now - queue[0])) + 1
                raise HTTPException(
                    429,
                    "Too many attempts. Please try again later.",
                    headers={"Retry-After": str(retry)},
                )
            queue.append(now)

    def clear(self, key: str) -> None:
        with self.lock:
            self.hits.pop(key, None)

    def _sweep(self, now: float) -> None:
        stale = [k for k, q in self.hits.items() if not q or now - q[-1] > self.window]
        for key in stale:
            del self.hits[key]