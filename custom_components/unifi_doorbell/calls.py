"""Live call state shared by the doorbell dashboards."""

from asyncio import TimerHandle, get_running_loop
from collections import deque
from collections.abc import Callable
from time import time

RING_TIMEOUT = 45


class CallState:
    """Track only the current doorbell call on the event loop."""

    def __init__(self, on_change: Callable[[], None]) -> None:
        self._on_change = on_change
        self._seen: deque[str] = deque(maxlen=32)
        self._timer: TimerHandle | None = None
        self._ring_at: float | None = None
        self._answered_at: float | None = None
        self._source: str | None = None
        self._name: str | None = None

    def snapshot(self) -> dict:
        """Show the HA identity only while audio is active."""
        active = self._answered_at is not None
        if active:
            state = "active"
        elif self._source is not None:
            state = "connecting"
        elif self._ring_at is not None:
            state = "ringing"
        else:
            state = "idle"
        return {
            "state": state,
            "name": self._name if active else None,
            "source": self._source if active else None,
            "ring_at": self._ring_at,
            "answered_at": self._answered_at,
        }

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
        if self._timer is None:
            return
        self._timer = None
        self._ring_at = None
        self._on_change()

    def reserve(self, name: str | None, source: str) -> None:
        """Mark setup in progress without announcing an answer."""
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

    def close(self) -> None:
        """Forget the speaker immediately. Failed setup leaves a pending ring intact."""
        if self._source is None:
            return
        self._source = self._name = self._answered_at = None
        if self._timer is None:
            self._ring_at = None
        self._on_change()

    def shutdown(self) -> None:
        """Drop all state when the integration unloads."""
        self._cancel_timer()
        self._source = self._name = self._answered_at = self._ring_at = None
        self._seen.clear()
