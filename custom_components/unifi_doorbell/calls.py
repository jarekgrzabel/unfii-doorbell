"""Short-lived call metadata shared by the doorbell dashboards."""

from asyncio import TimerHandle, get_running_loop
from collections import deque
from collections.abc import Callable
from time import time

RING_TIMEOUT = 45
HISTORY_LIMIT = 10


class CallLog:
    """Track one doorbell on the event loop, entirely in memory."""

    def __init__(self, on_change: Callable[[], None]) -> None:
        self._on_change = on_change
        self._history: deque[dict] = deque(maxlen=HISTORY_LIMIT)
        self._seen: deque[str] = deque(maxlen=32)
        self._timer: TimerHandle | None = None
        self._ring_at: float | None = None
        self._answered_at: float | None = None
        self._source: str | None = None
        self._name: str | None = None

    def _record(self, state: str, ended_at: float | None = None) -> dict:
        return {
            "state": state,
            "name": self._name,
            "source": self._source,
            "ring_at": self._ring_at,
            "answered_at": self._answered_at,
            "ended_at": ended_at,
        }

    def snapshot(self) -> dict:
        """Keep the most recent outcome visible until the next call."""
        if self._source is not None:
            current = self._record("connecting" if self._answered_at is None else "active")
        elif self._ring_at is not None:
            current = self._record("ringing")
        elif self._history:
            current = self._history[0].copy()
        else:
            current = self._record("idle")
        return {**current, "history": [row.copy() for row in self._history]}

    def _cancel_timer(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def ring(self, event_id: str) -> None:
        """Another press renews ringing, but cannot interrupt an active call."""
        if not event_id or event_id in self._seen:
            return
        self._seen.append(event_id)
        if self._answered_at is not None:
            return
        self._cancel_timer()
        self._ring_at = time()
        self._timer = get_running_loop().call_later(RING_TIMEOUT, self._expire)
        self._on_change()

    def _expire(self) -> None:
        self._timer = None
        # A connection in progress can still deliver its first audio frames.
        # If setup fails, close() finalizes this expired ring as missed.
        if self._source is None:
            self._finish("missed")
            self._on_change()

    def reserve(self, name: str | None, source: str) -> None:
        """Mark setup in progress without recording an answer."""
        if self._source is not None:
            return
        # The device type is just a display hint. Identity always comes from HA.
        self._name = name
        self._source = source
        self._on_change()

    def answered(self) -> None:
        """Only the first successful audio transmission counts as an answer."""
        if self._source is None or self._answered_at is not None:
            return
        self._cancel_timer()
        self._answered_at = time()
        self._on_change()

    def _finish(self, state: str) -> None:
        self._history.appendleft(self._record(state, time()))
        self._ring_at = self._answered_at = None

    def close(self) -> None:
        """End a call or restore the previous state after failed setup."""
        if self._source is None:
            return
        if self._answered_at is not None:
            self._finish("ended")
        self._source = self._name = None
        if self._ring_at is not None and self._timer is None:
            self._finish("missed")
        self._on_change()

    def shutdown(self) -> None:
        """Stop pending work when the integration unloads."""
        self._cancel_timer()
