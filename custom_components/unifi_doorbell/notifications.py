"""Opt-in Companion App alerts for calls that began with a real ring."""

import asyncio
import logging
import re
from time import time

from .calls import RING_TIMEOUT
from .const import MAX_DURATION
from .targets import resolve_entities

_LOGGER = logging.getLogger(__name__)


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


def notification_payload(tag, options, phase, call, camera):
    """Build fresh data for each state so old actions and names disappear."""
    pl = options.get("notify_language") == "pl"
    path = options["dashboard_path"]
    preview = f"{path}?unifi_doorbell=preview"
    actions = [{
        "action": "URI", "identifier": "DOORBELL_PREVIEW",
        "title": "Podgląd" if pl else "Preview",
        "uri": preview, "authenticationRequired": True,
    }]
    data = {"tag": tag, "url": preview, "clickAction": preview, "actions": actions}
    if phase == "ringing":
        message = "Ktoś czeka przy wejściu." if pl else "Someone is at the door."
        actions.insert(0, {
            "action": "URI", "identifier": "DOORBELL_ANSWER",
            "title": "Odbierz" if pl else "Answer",
            "uri": f"{path}?unifi_doorbell=answer", "authenticationRequired": True,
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


class DoorbellNotifications:
    """Serialize each phone independently and keep network I/O off the audio path."""

    def __init__(self, hass, entry):
        self._hass = hass
        self._entry = entry
        self._phase = None
        self._phones = set()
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
        elif self._phase == "ringing" and call["state"] == "active":
            phase = "active"
        elif call["ring_at"] is None:
            phase = "ended" if self._phase == "active" else "missed"
        else:
            return

        self._phase = phase if phase in ("ringing", "active") else None
        options = self._entry.options
        self._phones.intersection_update(_recipients(options))
        if not self._phones or not valid_dashboard_path(options.get("dashboard_path")):
            return
        pair = resolve_entities(self._hass, self._entry.data)
        if not pair:
            return
        tag = f"unifi-doorbell-{self._entry.entry_id}"
        for service in self._phones:
            # Coalesce obsolete updates when a phone is slow to respond.
            self._pending[service] = notification_payload(
                tag, options, phase, call, pair[0].entity_id
            )
            if service not in self._workers:
                self._workers[service] = self._entry.async_create_background_task(
                    self._hass, self._deliver(service), "doorbell notification", eager_start=False
                )

    async def _deliver(self, service):
        try:
            while service in self._pending:
                payload = self._pending.pop(service)
                if service not in _recipients(self._entry.options):
                    return
                if not self._hass.services.has_service("notify", service):
                    _LOGGER.warning("Selected Companion App notification service is unavailable")
                    return
                expiry = payload["data"].get("apns_headers", {}).get("apns-expiration")
                if expiry and int(expiry) <= time():
                    continue
                try:
                    async with asyncio.timeout(12):
                        await self._hass.services.async_call("notify", service, payload, blocking=True)
                except Exception as err:
                    # Third-party errors may contain private push data or URLs.
                    _LOGGER.warning("Companion App notification failed (%s)", type(err).__name__)
        finally:
            self._workers.pop(service, None)

    def shutdown(self):
        """Stop queued deliveries before the integration drops its state."""
        self._stopped = True
        self._pending.clear()
        for task in self._workers.values():
            task.cancel()
        self._workers.clear()
