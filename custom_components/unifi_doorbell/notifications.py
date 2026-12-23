"""Opt-in Companion App alerts for calls that began with a real ring."""

import asyncio
import logging
import re
from time import time

from .calls import RING_TIMEOUT
from .const import MAX_DURATION
from .targets import TargetUnavailable, camera_capabilities, resolve_entities, resolve_preview

_LOGGER = logging.getLogger(__name__)

# Give iOS a moment to register the activity with HA before a fast answer
# or dismissal. This never delays the regular alert or the audio session.
_REGISTRATION_GRACE = 2.0


def valid_dashboard_path(value: str) -> bool:
    """Only permit local dashboard paths, never commands or external links."""
    return (
        isinstance(value, str)
        and len(value) <= 256
        and re.fullmatch(r"/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*/?", value) is not None
        and value.split("/")[1].lower() not in {"api", "auth", "local", "redirect"}
    )


def _recipients(options):
    return {
        service for service in options.get("notify_services", ())
        if isinstance(service, str) and re.fullmatch(r"mobile_app_[a-z0-9_]+", service)
    }


def notification_payload(tag, options, phase, call, camera, *, live=False, talkback=True):
    """Build fresh data for each state so old actions and names disappear."""
    pl = options.get("notify_language") == "pl"
    path = options["dashboard_path"]
    preview = f"{path}?unifi_doorbell=preview"
    answer = f"{path}?unifi_doorbell=answer"
    destination = answer if live and talkback and phase == "ringing" else preview
    data = {"tag": tag, "url": destination, "clickAction": destination}
    # iOS mirrors this payload to the watch. URI action buttons there
    # would open the watch app instead of the intercom dashboard.
    if not live:
        data["actions"] = [{
            "action": "URI", "identifier": "DOORBELL_PREVIEW",
            "title": "Podgląd" if pl else "Preview",
            "uri": preview, "authenticationRequired": True,
        }]
    if phase == "ringing":
        message = "Ktoś czeka przy wejściu." if pl else "Someone is at the door."
        if live and talkback:
            message += " Odbierz na iPhonie." if pl else " Answer on your iPhone."
        elif talkback:
            data["actions"].insert(0, {
                "action": "URI", "identifier": "DOORBELL_ANSWER",
                "title": "Odbierz" if pl else "Answer",
                "uri": answer, "authenticationRequired": True,
            })
        if options.get("notify_image"):
            # The Companion App fetches the image using its own HA credentials.
            data.update(entity_id=camera, image=f"/api/camera_proxy/{camera}")
        data["apns_headers"] = {"apns-expiration": str(int(call["ring_at"] + RING_TIMEOUT))}
        data["ttl"] = RING_TIMEOUT
        data["priority"] = "high"
    else:
        data["push"] = {"sound": "none", "interruption-level": "passive"}
        data["alert_once"] = True
        if phase == "active":
            name = call["name"] or ("Domownik" if pl else "Someone")
            message = f"{name} rozmawia z gościem." if pl else f"{name} is talking to the visitor."
            data["apns_headers"] = {"apns-expiration": str(int(call["answered_at"] + MAX_DURATION))}
        elif phase == "ended":
            message = "Rozmowa zakończona." if pl else "Call ended."
        else:
            message = "Nieodebrane połączenie w HA." if pl else "Missed doorbell call in HA."
    return {"title": "Domofon" if pl else "Doorbell", "message": message, "data": data}


def _clear_activity(tag):
    return {"message": "clear_notification", "data": {"tag": tag}}


def activity_payload(tag, options, phase, call, *, talkback=True):
    """Keep the tap destination on every update and let iOS track elapsed time."""
    if phase not in ("ringing", "active"):
        return _clear_activity(tag)
    pl = options.get("notify_language") == "pl"
    path = options["dashboard_path"]
    data = {
        "tag": tag,
        "live_update": True,
        "notification_icon": "mdi:doorbell-video",
        "notification_icon_color": "#33D1B5",
        "relevance_score": 1.0,
    }
    if phase == "ringing":
        message = "Ktoś czeka przy wejściu. Dotknij, aby zobaczyć gościa." if pl else "Tap to see the visitor."
        expiry = call["ring_at"] + RING_TIMEOUT
        action = "answer" if talkback else "preview"
        data["url"] = f"{path}?unifi_doorbell={action}"
    else:
        name = call["name"] or ("Domownik" if pl else "Someone")
        message = f"{name} rozmawia z gościem." if pl else f"{name} is talking to the visitor."
        expiry = call["answered_at"] + MAX_DURATION
        data.update(
            url=f"{path}?unifi_doorbell=preview",
            notification_icon="mdi:phone-in-talk",
            # The elapsed timer replaces the message line on iOS.
            critical_text=name,
            chronometer=True,
            when=int(call["answered_at"]),
            silent=True,
        )
    data["apns_headers"] = {"apns-expiration": str(int(expiry))}
    return {"title": "Domofon" if pl else "Doorbell", "message": message, "data": data}


class DoorbellNotifications:
    """Serialize each phone independently and keep network I/O off the audio path."""

    def __init__(self, hass, entry):
        self._hass = hass
        self._entry = entry
        self._phase = None
        self._phones = set()
        self._live_phones = set()
        self._tag = f"unifi-doorbell-{entry.entry_id}"
        self._live_tag = f"{self._tag}-live"
        self._started = {}
        self._pending = {}
        self._workers = {}
        self._stopped = False

    def update(self, call):
        """Ignore previews, manual talk, setup attempts and repeated ring presses."""
        if self._stopped:
            return
        if self._phase is None:
            if call["ring_at"] is None:
                return
            phase = "ringing"
            self._phones = _recipients(self._entry.options)
            self._live_phones = self._phones.intersection(self._entry.options.get("live_services", ()))
        elif self._phase == "ringing" and call["state"] == "active":
            phase = "active"
        elif call["ring_at"] is None:
            phase = "ended" if self._phase == "active" else "missed"
        else:
            return

        self._phase = phase if phase in ("ringing", "active") else None
        options = self._entry.options
        self._phones.intersection_update(_recipients(options))
        pair = None
        if self._phones and valid_dashboard_path(options.get("dashboard_path")):
            pair = resolve_entities(self._hass, self._entry.data)
        talkback = False
        if pair and phase == "ringing":
            try:
                target = resolve_preview(self._hass, pair[0])
                talkback = camera_capabilities(self._hass, *pair, *target)["talkback"]
            except TargetUnavailable:
                # The ring itself remains useful even while the camera reconnects.
                pass
        # Cleanup does not require the camera to still be available. Never
        # send call details to a newly enabled phone halfway through a call.
        for service in self._live_phones:
            if not pair or service not in self._phones or service not in options.get("live_services", ()):
                self._enqueue(service, _clear_activity(self._live_tag))
            else:
                self._enqueue(service, activity_payload(
                    self._live_tag, options, phase, call, talkback=talkback
                ))
        if not pair:
            return
        for service in self._phones:
            self._enqueue(service, notification_payload(
                self._tag, options, phase, call, pair[0].entity_id,
                live=service in self._live_phones, talkback=talkback,
            ))

    def _enqueue(self, service, payload):
        """Coalesce updates per phone and tag. Neither channel blocks the other."""
        key = (service, payload["data"]["tag"])
        self._pending[key] = payload
        if key not in self._workers:
            self._workers[key] = self._entry.async_create_background_task(
                self._hass, self._deliver(key), "doorbell notification", eager_start=False
            )

    async def _deliver(self, key):
        service, tag = key
        live = tag == self._live_tag
        loop = asyncio.get_running_loop()
        try:
            while key in self._pending:
                if live and service in self._started:
                    remaining = self._started[service] + _REGISTRATION_GRACE - loop.time()
                    if remaining > 0:
                        await asyncio.sleep(remaining)
                payload = self._pending.pop(key)
                options = self._entry.options
                if live and (payload["message"] == "clear_notification"
                             or service not in options.get("live_services", ())
                             or service not in _recipients(options)):
                    if service in self._started:
                        await self._send(service, _clear_activity(tag))
                        self._started.pop(service, None)
                    continue
                if service not in _recipients(options):
                    continue
                expiry = payload["data"].get("apns_headers", {}).get("apns-expiration")
                if expiry and int(expiry) <= time():
                    continue
                if live:
                    self._started.setdefault(service, loop.time())
                await self._send(service, payload)
        finally:
            self._workers.pop(key, None)

    async def _send(self, service, payload, timeout=12):
        if not self._hass.services.has_service("notify", service):
            _LOGGER.warning("Selected Companion App notification service is unavailable")
            return
        try:
            async with asyncio.timeout(timeout):
                await self._hass.services.async_call("notify", service, payload, blocking=True)
        except Exception as err:
            # Third-party errors may contain private push data or URLs.
            _LOGGER.warning("Companion App notification failed (%s)", type(err).__name__)

    async def async_clear_activities(self):
        """Best effort when unloading while the phones are still ringing."""
        phones = tuple(self._started)
        self._started.clear()
        if phones:
            await asyncio.gather(*(
                self._send(service, _clear_activity(self._live_tag), timeout=3) for service in phones
            ))

    def shutdown(self):
        """Stop queued deliveries before the integration drops its state."""
        self._stopped = True
        self._pending.clear()
        for task in self._workers.values():
            task.cancel()
        self._workers.clear()
