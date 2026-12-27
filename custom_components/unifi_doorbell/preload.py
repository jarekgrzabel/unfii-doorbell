"""Use Home Assistant's shared camera preference only on explicit form saves."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.camera import (
    get_camera_from_entity_id,
    get_dynamic_camera_stream_settings,
)
from homeassistant.components.camera.const import DATA_CAMERA_PREFS
from homeassistant.components.camera.webrtc import async_call_webrtc_provider
from homeassistant.exceptions import HomeAssistantError

from .targets import CAMERA_ID, resolve_entities

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

PRELOAD = "preload_stream"


def _entity_id(hass: HomeAssistant, camera_id: str) -> str | None:
    """Resolve the registry UUID even if the configured speaker is offline."""
    pair = resolve_entities(hass, {CAMERA_ID: camera_id})
    return pair[0].entity_id if pair else None


async def async_get_preload(hass: HomeAssistant, camera_id: str) -> bool | None:
    """Read the real setting, without caching a second copy in entry options."""
    if not (entity_id := _entity_id(hass, camera_id)):
        return None
    try:
        settings = await get_dynamic_camera_stream_settings(hass, entity_id)
    except (HomeAssistantError, KeyError, ValueError):
        return None
    return settings.preload_stream


async def async_set_preload(hass: HomeAssistant, camera_id: str, enabled: bool) -> bool:
    """Mirror camera/update_prefs for one validated Protect camera only."""
    entity_id = _entity_id(hass, camera_id)
    if not entity_id or not isinstance(enabled, bool):
        return False
    try:
        current = await get_dynamic_camera_stream_settings(hass, entity_id)
        if entity_id != _entity_id(hass, camera_id):
            return False
        if current.preload_stream is enabled:
            return True
        camera = get_camera_from_entity_id(hass, entity_id)
        # HA owns this preference. Omitting orientation preserves image rotation.
        saved = await hass.data[DATA_CAMERA_PREFS].async_update(
            entity_id, preload_stream=enabled
        )
        if saved.get(PRELOAD) is not enabled or entity_id != _entity_id(hass, camera_id):
            return False
        if provider := camera.webrtc_provider:
            await async_call_webrtc_provider(
                provider.async_on_camera_prefs_update(camera),
                "notifying WebRTC provider of preferences update for",
                entity_id,
            )
    except (HomeAssistantError, OSError, KeyError, ValueError, AttributeError):
        # A provider may fail after HA persisted the preference. Never expose
        # its stream URL or overwrite the user's other camera preferences.
        return False
    return True
