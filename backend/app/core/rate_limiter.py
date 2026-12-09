import threading
import time
from collections import deque
from collections.abc import Callable


class RateLimiter:
    """Giới hạn tần suất kiểu sliding window, lưu trong RAM của một instance.

    An toàn khi gọi đồng thời từ threadpool (REST sync) và event loop (WebSocket).
    Khi chạy nhiều instance cần chuyển sang bộ đếm dùng chung (ví dụ Redis).
    """

    def __init__(self, limit: int, window_seconds: float, clock: Callable[[], float] = time.monotonic):
        if limit < 1 or window_seconds <= 0:
            raise ValueError("limit và window_seconds phải dương.")
        self.limit = limit
        self.window = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._next_cleanup = 0.0

    def check(self, key: str) -> float | None:
        """Ghi nhận một lượt; trả None nếu được phép, ngược lại số giây cần chờ."""
        now = self._clock()
        with self._lock:
            self._cleanup(now)
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return max(0.001, hits[0] + self.window - now)
            hits.append(now)
            return None

    def retry_after(self, key: str) -> float | None:
        """Như check() nhưng không ghi nhận lượt: None nếu còn lượt, ngược lại số giây cần chờ."""
        now = self._clock()
        with self._lock:
            hits = self._hits.get(key)
            if not hits:
                return None
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return max(0.001, hits[0] + self.window - now)
            return None

    def remaining(self, key: str) -> int:
        """Số lượt còn lại trong cửa sổ hiện tại (không ghi nhận lượt)."""
        now = self._clock()
        with self._lock:
            hits = self._hits.get(key)
            if not hits:
                return self.limit
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            return max(0, self.limit - len(hits))

    def forget(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def _cleanup(self, now: float) -> None:
        # Dọn key đã hết hạn định kỳ để bộ nhớ không tăng mãi.
        if now < self._next_cleanup:
            return
        self._next_cleanup = now + self.window
        expired = [key for key, hits in self._hits.items() if not hits or hits[-1] <= now - self.window]
        for key in expired:
            del self._hits[key]
