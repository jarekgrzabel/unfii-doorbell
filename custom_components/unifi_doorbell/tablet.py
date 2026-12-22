"""Temporarily show the intercom on one configured Fully Kiosk tablet."""

import asyncio
from dataclasses import dataclass
import logging
import re
import secrets
from urllib.parse import parse_qsl, urlsplit

from homeassistant.helpers import device_registry as dr

from .notifications import valid_dashboard_path

_LOGGER = logging.getLogger(__name__)
TEST_SECONDS = 25
_DOMAIN = "fully_kiosk"


def valid_origin(value):
    """Only allow an explicit HTTPS server origin without credentials or paths."""
    if not isinstance(value, str) or not re.fullmatch(
        r"https://(?:[a-zA-Z0-9][a-zA-Z0-9.-]*|\[[a-fA-F0-9:]+\])(?::[0-9]{1,5})?", value
    ):
        return False
    try:
        url = urlsplit(value)
        return bool(url.hostname and url.port != 0)
    except ValueError:
        return False


def resolve_tablet(hass, device_id):
    """Reuse the loaded HA client. Never read or duplicate Fully credentials."""
    if not device_id:
        return None
    device = dr.async_get(hass).async_get(device_id)
    if not device or device.disabled_by:
        return None
    for entry_id in device.config_entries:
        entry = hass.config_entries.async_get_entry(entry_id)
        if not entry or entry.domain != _DOMAIN or entry.state.value != "loaded":
            continue
        coordinator = getattr(entry, "runtime_data", None)
        if not coordinator or not coordinator.data:
            continue
        if (_DOMAIN, coordinator.data.get("deviceID")) in device.identifiers:
            return getattr(coordinator, "fully", None)
    return None


def _previous_page(origin, current):
    """Keep local dashboard paths and kiosk flags, never replay auth or action links."""
    fallback = origin + "/"
    if not isinstance(current, str) or not current.startswith(fallback):
        return fallback
    try:
        url = urlsplit(current)
    except ValueError:
        return fallback
    if url.path != "/" and not valid_dashboard_path(url.path):
        return fallback
    flags = [
        part for part in url.query.split("&")
        if re.fullmatch(r"(?:kiosk|hide_header|hide_sidebar|disable_km)(?:=(?:1|0|true|false))?", part)
    ]
    return origin + url.path + ("?" + "&".join(flags) if flags else "")


@dataclass
class _View:
    client: object
    previous: str
    url: str
    session: str
    test: bool

    def owns(self, current):
        """A different dashboard, a manual visit or a later session wins."""
        if not isinstance(current, str) or current.partition("?")[0] != self.url.partition("?")[0]:
            return False
        query = dict(parse_qsl(urlsplit(current).query))
        return query.get("ud_session") == self.session and query.get("unifi_doorbell") == "tablet"


class TabletPanel:
    """Serialize tablet I/O separately from phone alerts and audio frames."""

    def __init__(self, hass, entry):
        self._hass = hass
        self._entry = entry
        self._lock = asyncio.Lock()
        self._mode = None
        self._view = None
        self._ring = False
        self._timer = None
        self._stopped = False

    def _schedule(self):
        self._entry.async_create_background_task(
            self._hass, self._apply(), "doorbell tablet", eager_start=False
        )

    def _cancel_timer(self):
        if self._timer:
            self._timer.cancel()
            self._timer = None

    def update(self, call):
        """A real press takes priority over a tablet-only test."""
        if self._stopped:
            return
        if call["ring_at"] is not None and not self._ring:
            self._ring = True
            if self._entry.options.get("tablet_id"):
                self._cancel_timer()
                self._mode = "ring"
                self._schedule()
        elif self._ring and call["state"] == "idle":
            self._ring = False
            if self._mode == "ring":
                self._mode = None
                self._schedule()

    async def async_test(self):
        """Preview only. Do not generate ring events or touch the microphone."""
        if self._stopped or self._ring or self._mode or self._view:
            return False
        self._mode = "test"
        shown = await self._apply()
        if self._mode != "test":
            return False
        if not shown:
            self._mode = None
            # A timed-out load can still take effect on the tablet.
            if self._view:
                self._schedule()
            return False
        self._timer = asyncio.get_running_loop().call_later(TEST_SECONDS, self._finish_test)
        return True

    def _finish_test(self):
        self._timer = None
        if self._mode == "test":
            self._mode = None
            self._schedule()

    async def async_return(self, session):
        """Only the currently displayed card can request an early return."""
        if not self._view or self._view.session != session:
            return False
        self._cancel_timer()
        self._mode = None
        return await self._apply()

    def stop(self):
        self._stopped = True
        self._cancel_timer()
        self._mode = None

    async def async_shutdown(self):
        self.stop()
        await self._apply()

    async def _apply(self):
        async with self._lock:
            restoring = self._mode is None
            try:
                async with asyncio.timeout(10):
                    if restoring:
                        return await self._restore()
                    return await self._show()
            except Exception as err:
                if restoring and not self._mode:
                    self._view = None
                # Fully exceptions may contain credentials, URLs or browser details.
                _LOGGER.warning("Fully Kiosk intercom request failed (%s)", type(err).__name__)
                return False

    async def _show(self):
        options = self._entry.options
        origin = options.get("tablet_origin")
        path = options.get("dashboard_path")
        if not valid_origin(origin) or not valid_dashboard_path(path):
            return False
        client = resolve_tablet(self._hass, options.get("tablet_id"))
        if client is None:
            _LOGGER.warning("Configured Fully Kiosk tablet is unavailable")
            return False
        # A cached current_page sensor can lag by an entire polling interval.
        info = await client.getDeviceInfo()
        if not self._mode:
            return False
        current = info.get("currentPage")
        previous = _previous_page(origin, current)
        if self._view and self._view.owns(current):
            if self._view.test == (self._mode == "test"):
                return True
            previous = self._view.previous
        if not info.get("screenOn"):
            await client.screenOn()
        if info.get("isInScreensaver"):
            await client.stopScreensaver()
        if info.get("foregroundApp") != "de.ozerov.fully":
            await client.toForeground()
        if not self._mode:
            return False
        test = self._mode == "test"
        session = secrets.token_hex(8)
        url = f"{origin}{path}?unifi_doorbell=tablet&ud_session={session}"
        if test:
            url += "&ud_test=1"
        self._view = _View(client, previous, url, session, test)
        await client.loadUrl(url)
        return True

    async def _restore(self):
        view = self._view
        if not view:
            return False
        # A fast hangup can arrive while the WebView is still navigating.
        for attempt in range(3):
            try:
                info = await view.client.getDeviceInfo()
                if self._mode:
                    return False
                current = info.get("currentPage")
                if view.owns(current):
                    await view.client.loadUrl(view.previous)
                    self._view = None
                    return True
                if current and current != view.previous:
                    break
            except Exception:
                if attempt == 2:
                    raise
            if attempt < 2:
                await asyncio.sleep(0.5)
        self._view = None
        return False
