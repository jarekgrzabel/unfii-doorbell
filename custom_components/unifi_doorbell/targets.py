"""Resolve the selected Protect camera and speaker on every connection."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.helpers import device_registry as dr, entity_registry as er

if TYPE_CHECKING:
    from collections.abc import Mapping

    from homeassistant.core import HomeAssistant

CAMERA_ID = "camera_id"
SPEAKER_ID = "speaker_id"
PROTECT = "unifiprotect"
SUPPORTED_MODELS = {"G4 Doorbell Pro PoE", "UVC G4 Doorbell Pro PoE"}


class TargetUnavailable(Exception):
    """A stable reason code for both setup and WebSocket clients."""


def supports_talkback(api) -> bool:
    """Check client support without asking Protect to open an audio session."""
    return callable(getattr(api, "create_talkback_session_public", None))


def resolve_target(hass: HomeAssistant, camera: er.RegistryEntry, speaker: er.RegistryEntry):
    """Read the loaded Protect client's own cache. Never expose its credentials."""
    entry = hass.config_entries.async_get_entry(camera.config_entry_id)
    if not entry or entry.domain != PROTECT or entry.state.value != "loaded":
        raise TargetUnavailable("protect_unavailable")
    for entity in (camera, speaker):
        state = hass.states.get(entity.entity_id)
        if not state or state.state == STATE_UNAVAILABLE:
            raise TargetUnavailable("device_unavailable")
    api = getattr(getattr(entry, "runtime_data", None), "api", None)
    if not api or not getattr(api, "has_public_bootstrap", False):
        raise TargetUnavailable("api_unavailable")
    mac = camera.unique_id.partition("_")[0].replace(":", "").lower()
    if len(mac) != 12:
        raise TargetUnavailable("invalid_pair")
    for public in api.public_bootstrap.cameras.values():
        if public.mac.replace(":", "").lower() == mac:
            return api, public.id
    raise TargetUnavailable("api_unavailable")


def resolve_entities(
    hass: HomeAssistant, data: Mapping[str, str]
) -> tuple[er.RegistryEntry, er.RegistryEntry] | None:
    """Follow entity renames, but never silently switch to a replacement device."""
    camera_id = data.get(CAMERA_ID)
    speaker_id = data.get(SPEAKER_ID)
    if not isinstance(camera_id, str) or not isinstance(speaker_id, str):
        return None

    registry = er.async_get(hass)
    camera = registry.async_get(camera_id)
    speaker = registry.async_get(speaker_id)
    # async_get accepts either an entity ID or a registry UUID. Only trust UUIDs
    # here, so reusing a deleted entity's name cannot redirect the microphone.
    if not (
        camera
        and speaker
        and camera.id == camera_id
        and speaker.id == speaker_id
        and not camera.disabled
        and not speaker.disabled
        and camera.entity_id.startswith("camera.")
        and speaker.entity_id.startswith("media_player.")
        and camera.platform == speaker.platform == PROTECT
        and camera.device_id
        and camera.device_id == speaker.device_id
        and camera.config_entry_id
        and camera.config_entry_id == speaker.config_entry_id
    ):
        return None
    device = dr.async_get(hass).async_get(camera.device_id)
    if not device or device.model not in SUPPORTED_MODELS:
        return None
    return camera, speaker
