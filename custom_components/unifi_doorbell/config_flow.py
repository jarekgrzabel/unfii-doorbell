"""Configure one UniFi Doorbell using entities from the Protect integration."""

from __future__ import annotations

from typing import TYPE_CHECKING

import probatio

from homeassistant.components.camera import StreamType, get_camera_from_entity_id
from homeassistant.config_entries import ConfigFlow
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.selector import BooleanSelector, EntitySelector, EntitySelectorConfig

from .const import DOMAIN
from .targets import (
    CAMERA_ID,
    PROTECT,
    SPEAKER_ID,
    SUPPORTED_MODELS,
    TargetUnavailable,
    resolve_entities,
    resolve_target,
    supports_talkback,
)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry, ConfigFlowResult
    from homeassistant.core import HomeAssistant


def _choices(hass: HomeAssistant) -> dict[str, list[str]]:
    """Offer only enabled entities from supported devices with both roles."""
    entries = hass.config_entries.async_entries(PROTECT)
    if not entries:
        raise TargetUnavailable("protect_missing")
    loaded = [entry for entry in entries if entry.state.value == "loaded"]
    if not loaded:
        raise TargetUnavailable("protect_unavailable")

    registry, devices = er.async_get(hass), dr.async_get(hass)
    choices: dict[str, list[str]] = {"camera": [], "media_player": []}
    found_device = False
    for entry in loaded:
        by_device: dict[str, dict[str, list[str]]] = {}
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
            domain = entity.entity_id.partition(".")[0]
            if entity.platform != PROTECT or not entity.device_id or domain not in choices:
                continue
            device = devices.async_get(entity.device_id)
            if not device or device.model not in SUPPORTED_MODELS:
                continue
            found_device = True
            if not entity.disabled:
                by_device.setdefault(entity.device_id, {}).setdefault(domain, []).append(
                    entity.entity_id
                )
        for pair in by_device.values():
            if pair.keys() == choices.keys():
                for domain, entities in pair.items():
                    choices[domain].extend(entities)

    if not choices["camera"]:
        raise TargetUnavailable("entities_missing" if found_device else "unsupported_device")
    return choices


def _schema(choices: dict[str, list[str]]) -> probatio.Schema:
    return probatio.Schema({
        probatio.Required(role): EntitySelector(
            EntitySelectorConfig(
                filter={"domain": domain, "integration": PROTECT},
                include_entities=choices[domain],
            )
        )
        for role, domain in (("camera", "camera"), ("speaker", "media_player"))
    })


def _has_webrtc(hass: HomeAssistant, entity_id: str) -> bool:
    """Check advertised receive support only. Never open a stream in setup."""
    try:
        camera = get_camera_from_entity_id(hass, entity_id)
        return StreamType.WEB_RTC in camera.camera_capabilities.frontend_stream_types
    except HomeAssistantError:
        return False


class UniFiDoorbellConfigFlow(ConfigFlow, domain=DOMAIN):
    """Select or replace the camera and speaker as a pair."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, str] | None = None
    ) -> ConfigFlowResult:
        """Create a single intercom."""
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        return self._select_pair(user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, str] | None = None
    ) -> ConfigFlowResult:
        """Allow replacing the configured pair without deleting the integration."""
        return self._select_pair(user_input, self._get_reconfigure_entry())

    def _select_pair(
        self, user_input: dict[str, str] | None, entry: ConfigEntry | None = None
    ) -> ConfigFlowResult:
        try:
            choices = _choices(self.hass)
        except TargetUnavailable as err:
            return self.async_abort(reason=str(err))

        errors: dict[str, str] = {}
        suggestions = user_input
        if user_input is not None:
            registry = er.async_get(self.hass)
            camera = registry.async_get(user_input["camera"])
            speaker = registry.async_get(user_input["speaker"])
            if camera and speaker:
                self._doorbell_pair = {CAMERA_ID: camera.id, SPEAKER_ID: speaker.id}
                self._doorbell_entry = entry
                try:
                    return self._validate_pair()
                except TargetUnavailable as err:
                    errors["base"] = str(err)
            else:
                errors["base"] = "invalid_pair"
        elif entry is not None and (pair := resolve_entities(self.hass, entry.data)):
            suggestions = {"camera": pair[0].entity_id, "speaker": pair[1].entity_id}

        return self.async_show_form(
            step_id="user" if entry is None else "reconfigure",
            data_schema=self.add_suggested_values_to_schema(_schema(choices), suggestions),
            errors=errors,
        )

    def _validate_pair(self, *, allow_preview: bool = False) -> ConfigFlowResult:
        """Revalidate the original UUIDs after a warning or entity rename."""
        if not (pair := resolve_entities(self.hass, self._doorbell_pair)):
            raise TargetUnavailable("invalid_pair")
        api, _ = resolve_target(self.hass, *pair)
        if not supports_talkback(api):
            raise TargetUnavailable("talkback_missing")
        if not allow_preview and not _has_webrtc(self.hass, pair[0].entity_id):
            return self.async_show_form(
                step_id="stream",
                data_schema=probatio.Schema({
                    probatio.Optional("allow_preview", default=False): BooleanSelector(),
                }),
            )
        if self._doorbell_entry is not None:
            return self.async_update_reload_and_abort(
                self._doorbell_entry, data_updates=self._doorbell_pair, reload_even_if_entry_is_unchanged=False
            )
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        return self.async_create_entry(title="UniFi Doorbell", data=self._doorbell_pair)

    async def async_step_stream(
        self, user_input: dict[str, bool] | None = None
    ) -> ConfigFlowResult:
        """Retry discovery or let the user finish before WebRTC becomes available."""
        try:
            return self._validate_pair(allow_preview=(user_input or {}).get("allow_preview", False))
        except TargetUnavailable as err:
            return self.async_abort(reason=str(err))
