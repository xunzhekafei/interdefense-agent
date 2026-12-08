# -*- coding: utf-8 -*-
"""进程内滑动窗口限流；单实例部署足够，重启清零。"""
import math
import threading
import time
from collections import deque


class RateLimiter:
    def __init__(self, per_minute: int = 60, per_session_hour: int = 30):
        self.per_minute = max(1, int(per_minute))
        self.per_session_hour = max(1, int(per_session_hour))
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _hit(key: str, hits: dict[str, deque[float]], limit: int,
             window: float, now: float) -> tuple[bool, int]:
        queue = hits.get(key)
        if queue is None:
            queue = hits[key] = deque()
        while queue and queue[0] <= now - window:
            queue.popleft()
        if len(queue) >= limit:
            retry = max(1, math.ceil(queue[0] + window - now))
            return False, retry
        queue.append(now)
        return True, 0

    def check(self, ip: str, session_id: str | None = None) -> tuple[bool, int]:
        """返回 (是否允许, Retry-After 秒数)。先查 IP，再查 session。"""
        now = time.monotonic()
        with self._lock:
            allowed, retry = self._hit(
                f"ip:{ip}", self._hits, self.per_minute, 60.0, now)
            if not allowed:
                return False, retry
            if session_id:
                allowed, retry = self._hit(
                    f"session:{session_id}", self._hits,
                    self.per_session_hour, 3600.0, now)
                if not allowed:
                    return False, retry
            return True, 0
