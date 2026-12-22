"""Resolve the selected Protect camera and speaker on every connection."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.helpers import device_registry as dr, entity_registry as er

if TYPE_CHECKING:
    from collections.abc import Mapping

    from homeassistant.core import HomeAssistant

CAMERA_ID = "camera_id"
SPEAKER_ID = "speaker_id"
PROTECT = "unifiprotect"
SUPPORTED_MODELS = {"G4 Doorbell Pro PoE", "UVC G4 Doorbell Pro PoE"}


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
