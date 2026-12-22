"""Configure one UniFi Doorbell using entities from the Protect integration."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import probatio

from homeassistant.components.camera import StreamType, get_camera_from_entity_id
from homeassistant.config_entries import ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.selector import (
    BooleanSelector,
    DeviceSelector,
    DeviceSelectorConfig,
    EntitySelector,
    EntitySelectorConfig,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .const import DOMAIN
from .notifications import valid_dashboard_path
from .tablet import resolve_tablet, valid_origin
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

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Phone and tablet settings take effect on the next ring without a reload."""
        return DoorbellOptionsFlow()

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


class DoorbellOptionsFlow(OptionsFlow):
    """Choose Companion App notifications and an optional Fully Kiosk tablet."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Recheck the available targets when the user submits the form."""
        services = sorted(
            name for name in self.hass.services.async_services().get("notify", {})
            if name.startswith("mobile_app_") and name != "mobile_app_"
        )
        language = "pl" if self.hass.config.language == "pl" else "en"
        errors: dict[str, str] = {}
        values = self.config_entry.options if user_input is None else user_input
        selected = list(dict.fromkeys(values.get("notify_services", [])))
        available = [name for name in selected if name in services]
        # Live Activities are a per-recipient preference, never a second recipient list.
        live = [name for name in available if name in values.get("live_services", ())]
        if available != selected:
            errors["notify_services"] = "phone_unavailable"

        if user_input is not None:
            path = user_input.get("dashboard_path", "").strip()
            tablet = user_input.get("tablet_id", "")
            if (selected or tablet or path) and not valid_dashboard_path(path):
                errors["dashboard_path"] = "invalid_dashboard_path"
            if tablet:
                origin = user_input.get("tablet_origin", "").strip().removesuffix("/")
                if not valid_origin(origin):
                    errors["tablet_origin"] = "invalid_tablet_origin"
                if resolve_tablet(self.hass, tablet) is None:
                    errors["tablet_id"] = "tablet_unavailable"
            if not errors:
                options = {
                    "notify_services": selected,
                    "live_services": live,
                    "dashboard_path": path,
                    "notify_image": user_input.get("notify_image", False),
                    "notify_language": user_input.get("notify_language", language),
                }
                if tablet:
                    options.update(tablet_id=tablet, tablet_origin=origin)
                return self.async_create_entry(data=options)

        schema = probatio.Schema({
            probatio.Optional("notify_services", default=list): SelectSelector(
                SelectSelectorConfig(options=services, multiple=True, mode=SelectSelectorMode.LIST)
            ),
            probatio.Optional("live_services", default=list): SelectSelector(
                SelectSelectorConfig(options=services, multiple=True, mode=SelectSelectorMode.LIST)
            ),
            probatio.Optional("tablet_id"): DeviceSelector(
                DeviceSelectorConfig(filter={"integration": "fully_kiosk"})
            ),
            probatio.Optional("tablet_origin"): TextSelector(),
            probatio.Optional("dashboard_path"): TextSelector(),
            probatio.Optional("notify_image", default=False): BooleanSelector(),
            probatio.Required("notify_language", default=language): SelectSelector(
                SelectSelectorConfig(options=[
                    SelectOptionDict(value="pl", label="Polski"),
                    SelectOptionDict(value="en", label="English"),
                ])
            ),
        })
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                schema, {**values, "notify_services": available, "live_services": live}
            ),
            errors=errors,
        )
