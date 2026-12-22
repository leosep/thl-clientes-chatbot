"""In-memory rate limiter (per process)."""

import threading
import time


class RateLimiter:
    """Thread-safe sliding window limiter."""
    
    def __init__(self, max_requests: int = 30, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.requests = {}  # {identifier: [timestamps]}
        self._lock = threading.Lock()
        self._last_cleanup = time.monotonic()
    
    def _recent(self, identifier, now):
        return [ts for ts in self.requests.get(identifier, [])
                if now - ts < self.window_seconds]
    
    def _cleanup(self, now):
        """Forget idle identifiers so memory does not grow forever."""
        if now - self._last_cleanup < self.window_seconds:
            return
        self._last_cleanup = now
        self.requests = {
            key: recent for key in self.requests
            if (recent := self._recent(key, now))
        }
    
    def is_allowed(self, identifier) -> bool:
        """Count a request and check whether it is within the limit."""
        now = time.monotonic()
        with self._lock:
            self._cleanup(now)
            recent = self._recent(identifier, now)
            allowed = len(recent) < self.max_requests
            if allowed:
                recent.append(now)
            self.requests[identifier] = recent
            return allowed
    
    def get_remaining(self, identifier) -> int:
        """Get remaining requests for identifier."""
        with self._lock:
            return max(0, self.max_requests - len(self._recent(identifier, time.monotonic())))
    
    def reset(self, identifier):
        """Forget the requests of an identifier."""
        with self._lock:
            self.requests.pop(identifier, None)
