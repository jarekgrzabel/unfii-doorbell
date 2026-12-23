"""Discover the configured Protect camera's capabilities without opening streams."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.helpers import device_registry as dr, entity_registry as er

if TYPE_CHECKING:
    from collections.abc import Mapping

    from homeassistant.core import HomeAssistant

CAMERA_ID = "camera_id"
SPEAKER_ID = "speaker_id"
PROTECT = "unifiprotect"


class TargetUnavailable(Exception):
    """A stable reason code for both setup and WebSocket clients."""


def supports_talkback(api) -> bool:
    """Check client support without asking Protect to open an audio session."""
    return callable(getattr(api, "create_talkback_session_public", None))


def _available(hass, entity) -> bool:
    state = hass.states.get(entity.entity_id)
    return state is not None and state.state != STATE_UNAVAILABLE


def resolve_preview(hass: HomeAssistant, camera: er.RegistryEntry):
    """Keep HA video available even if Protect has no public talkback target."""
    entry = hass.config_entries.async_get_entry(camera.config_entry_id)
    if not entry or entry.domain != PROTECT or entry.state.value != "loaded":
        raise TargetUnavailable("protect_unavailable")
    if not _available(hass, camera):
        raise TargetUnavailable("device_unavailable")
    api = getattr(getattr(entry, "runtime_data", None), "api", None)
    if not getattr(api, "has_public_bootstrap", False):
        return None, None
    # Protect camera entities can represent different channels of one device.
    # Only a unique match to this entry's cached device can receive audio.
    mac = camera.unique_id.partition("_")[0].replace(":", "").lower()
    if not re.fullmatch(r"[a-f0-9]{12}", mac):
        return None, None
    matches = [
        public for public in api.public_bootstrap.cameras.values()
        if (public.mac or "").replace(":", "").lower() == mac
    ]
    if len(matches) != 1 or not matches[0].id:
        return None, None
    return api, matches[0]


def _same_device(camera, entity) -> bool:
    return (
        entity.platform == PROTECT and not entity.disabled
        and entity.device_id == camera.device_id
        and entity.config_entry_id == camera.config_entry_id
    )


def is_speaker(camera, entity) -> bool:
    """Apply the same pairing rules in setup and on each connection."""
    return entity.entity_id.startswith("media_player.") and _same_device(camera, entity)


def is_ring_entity(hass, camera, entity) -> bool:
    """Recognize the Protect doorbell event, including before its first press."""
    if not entity.entity_id.startswith("event.") or not _same_device(camera, entity):
        return False
    state = hass.states.get(entity.entity_id)
    if state is None or state.state == STATE_UNAVAILABLE:
        return False
    attributes = getattr(state, "attributes", {})
    return (
        getattr(entity, "translation_key", None) == "doorbell"
        or "ring" in (attributes.get("event_types") or ())
        or attributes.get("event_type") == "ring"
    )


def _reported(flags, field: str) -> bool | None:
    """uiprotect may default an omitted feature flag to False."""
    fields = getattr(flags, "model_fields_set", None)
    if fields is not None and field not in fields:
        return None
    value = getattr(flags, field, None)
    return value if isinstance(value, bool) else None


def camera_capabilities(hass, camera, speaker, api, public) -> dict[str, bool | None]:
    """Return hints from HA and Protect. Only a user-started call tests RTP."""
    flags = getattr(public, "feature_flags", None)
    has_speaker = (
        speaker is not None and is_speaker(camera, speaker)
        and _available(hass, speaker) and _reported(flags, "has_speaker") is not False
    )
    return {
        "microphone": _reported(flags, "has_mic"),
        "speaker": has_speaker,
        "talkback": has_speaker and public is not None and supports_talkback(api),
        "ring": any(
            is_ring_entity(hass, camera, entity)
            for entity in er.async_entries_for_device(er.async_get(hass), camera.device_id)
        ),
    }


def resolve_entities(
    hass: HomeAssistant, data: Mapping[str, str]
) -> tuple[er.RegistryEntry, er.RegistryEntry | None] | None:
    """Follow entity renames, but never silently switch to a replacement device."""
    camera_id = data.get(CAMERA_ID)
    speaker_id = data.get(SPEAKER_ID)
    if not isinstance(camera_id, str) or (speaker_id is not None and not isinstance(speaker_id, str)):
        return None

    registry = er.async_get(hass)
    camera = registry.async_get(camera_id)
    # async_get accepts either an entity ID or a registry UUID. Only trust UUIDs
    # here, so reusing a deleted entity's name cannot redirect the microphone.
    if not (
        camera
        and camera.id == camera_id
        and not camera.disabled
        and camera.entity_id.startswith("camera.")
        and camera.platform == PROTECT
        and camera.device_id
        and camera.config_entry_id
        and dr.async_get(hass).async_get(camera.device_id)
    ):
        return None
    if not speaker_id:
        return camera, None
    speaker = registry.async_get(speaker_id)
    if not (speaker and speaker.id == speaker_id and is_speaker(camera, speaker)):
        return None
    return camera, speaker
