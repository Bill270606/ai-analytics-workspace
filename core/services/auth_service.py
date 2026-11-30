"""Login protection: slow down password guessing.

After MAX_LOGIN_ATTEMPTS wrong passwords for the same email, further attempts for that
email are refused for LOCKOUT_MINUTES, even with the right password. A correct login
resets the counter.

The counts are kept in memory (one Streamlit server process serves every visitor), so
they reset when the app restarts. That is enough to stop simple guessing scripts.
"""

import threading
import time

from config import settings

_lock = threading.Lock()          # several browser sessions run in parallel threads
_failures: dict[str, list[float]] = {}


def _key(email: str) -> str:
    return (email or "").strip().lower()


def seconds_locked(email: str, now: float | None = None) -> int:
    """How many seconds this email must still wait (0 = may try now)."""
    now = time.time() if now is None else now
    window = settings.LOCKOUT_MINUTES * 60
    with _lock:
        recent = [t for t in _failures.get(_key(email), []) if now - t < window]
        _failures[_key(email)] = recent
        if len(recent) < settings.MAX_LOGIN_ATTEMPTS:
            return 0
        return int(window - (now - recent[-settings.MAX_LOGIN_ATTEMPTS])) + 1


def record_failure(email: str, now: float | None = None) -> None:
    with _lock:
        _failures.setdefault(_key(email), []).append(time.time() if now is None else now)


def record_success(email: str) -> None:
    with _lock:
        _failures.pop(_key(email), None)
