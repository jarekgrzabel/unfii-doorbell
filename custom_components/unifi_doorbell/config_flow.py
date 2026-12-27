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
from .preload import PRELOAD, async_get_preload, async_set_preload
from .tablet import resolve_tablet, valid_origin
from .targets import (
    CAMERA_ID,
    PROTECT,
    SPEAKER_ID,
    TargetUnavailable,
    camera_capabilities,
    is_speaker,
    resolve_entities,
    resolve_preview,
)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry, ConfigFlowResult
    from homeassistant.core import HomeAssistant


def _cameras(hass: HomeAssistant) -> list[str]:
    """Offer enabled Protect cameras, including devices without speakers."""
    entries = hass.config_entries.async_entries(PROTECT)
    if not entries:
        raise TargetUnavailable("protect_missing")
    loaded = [entry for entry in entries if entry.state.value == "loaded"]
    if not loaded:
        raise TargetUnavailable("protect_unavailable")

    registry, devices = er.async_get(hass), dr.async_get(hass)
    choices = sorted(
        entity.entity_id
        for entry in loaded
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id)
        if entity.platform == PROTECT
        and entity.entity_id.startswith("camera.")
        and not entity.disabled
        and entity.device_id
        and devices.async_get(entity.device_id)
    )
    if not choices:
        raise TargetUnavailable("entities_missing")
    return choices


def _selector(domain: str, choices: list[str]) -> EntitySelector:
    return EntitySelector(EntitySelectorConfig(
        filter={"domain": domain, "integration": PROTECT}, include_entities=choices,
    ))


def _has_webrtc(hass: HomeAssistant, entity_id: str) -> bool:
    """Check advertised receive support only. Never open a stream in setup."""
    try:
        camera = get_camera_from_entity_id(hass, entity_id)
        return StreamType.WEB_RTC in camera.camera_capabilities.frontend_stream_types
    except HomeAssistantError:
        return False


class UniFiDoorbellConfigFlow(ConfigFlow, domain=DOMAIN):
    """Select the camera first so only its own speakers can be offered."""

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
        return await self._select_camera(user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, str] | None = None
    ) -> ConfigFlowResult:
        """Allow replacing the configured pair without deleting the integration."""
        return await self._select_camera(user_input, self._get_reconfigure_entry())

    async def _select_camera(
        self, user_input: dict[str, str] | None, entry: ConfigEntry | None = None
    ) -> ConfigFlowResult:
        try:
            choices = _cameras(self.hass)
        except TargetUnavailable as err:
            return self.async_abort(reason=str(err))

        errors: dict[str, str] = {}
        suggestions = user_input
        if user_input is not None:
            camera = er.async_get(self.hass).async_get(user_input["camera"])
            if camera and camera.entity_id in choices:
                # data_updates merges on reconfiguration, so explicitly clear a
                # previous speaker unless the user selects one on the next step.
                self._doorbell_pair = {CAMERA_ID: camera.id, SPEAKER_ID: ""}
                self._doorbell_entry = entry
                try:
                    return await self._speaker_form()
                except TargetUnavailable as err:
                    errors["base"] = str(err)
            else:
                errors["base"] = "invalid_pair"
        elif entry is not None and (pair := resolve_entities(self.hass, {**entry.data, SPEAKER_ID: ""})):
            suggestions = {"camera": pair[0].entity_id}

        schema = probatio.Schema({probatio.Required("camera"): _selector("camera", choices)})
        return self.async_show_form(
            step_id="user" if entry is None else "reconfigure",
            data_schema=self.add_suggested_values_to_schema(schema, suggestions),
            errors=errors,
        )

    async def _speaker_form(self) -> ConfigFlowResult:
        """Report cached capabilities without opening a stream or talkback session."""
        if not (pair := resolve_entities(self.hass, self._doorbell_pair)):
            raise TargetUnavailable("invalid_pair")
        camera, _ = pair
        api, public = resolve_preview(self.hass, camera)
        speakers = [
            entity
            for entity in er.async_entries_for_device(er.async_get(self.hass), camera.device_id)
            if is_speaker(camera, entity)
        ]
        # Keep the original UUIDs. A reused entity name must never redirect voice.
        self._speaker_ids = {speaker.entity_id: speaker.id for speaker in speakers}
        fields = {}
        suggestions = {}
        entry = self._doorbell_entry
        same_camera = entry is not None and entry.data.get(CAMERA_ID) == camera.id
        if speakers:
            fields[probatio.Optional("speaker")] = _selector("media_player", sorted(self._speaker_ids))
            if same_camera:
                for speaker in speakers:
                    if speaker.id == entry.data.get(SPEAKER_ID):
                        suggestions["speaker"] = speaker.entity_id

        # A new selection offers to enable preload. Declining must never turn
        # off an existing shared stream. An existing selection is editable.
        self._preload_initial = await async_get_preload(self.hass, camera.id) if same_camera else False
        self._preload_change = None
        if self._preload_initial is not None:
            default = self._preload_initial if same_camera else True
            fields[probatio.Required(PRELOAD, default=default)] = BooleanSelector()

        caps = [
            camera_capabilities(self.hass, camera, speaker, api, public)
            for speaker in speakers or [None]
        ]
        marks = {True: "✓", False: "–", None: "?"}
        return self.async_show_form(
            step_id="speaker",
            data_schema=self.add_suggested_values_to_schema(probatio.Schema(fields), suggestions),
            description_placeholders={
                "webrtc": marks[_has_webrtc(self.hass, camera.entity_id)],
                "ring": marks[caps[0]["ring"]],
                "microphone": marks[caps[0]["microphone"]],
                "talkback": marks[any(cap["talkback"] for cap in caps)],
            },
        )

    async def async_step_speaker(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """An empty selection saves a camera without permission to send audio."""
        try:
            if user_input is None:
                return await self._speaker_form()
            speaker = user_input.get("speaker")
            if speaker and speaker not in self._speaker_ids:
                raise TargetUnavailable("invalid_pair")
            self._doorbell_pair[SPEAKER_ID] = self._speaker_ids[speaker] if speaker else ""
            requested = user_input.get(PRELOAD)
            self._preload_change = (
                requested
                if self._preload_initial is not None and requested != self._preload_initial
                else None
            )
            return await self._validate_pair()
        except TargetUnavailable as err:
            return self.async_abort(reason=str(err))

    async def _validate_pair(self, *, allow_preview: bool = False) -> ConfigFlowResult:
        """Revalidate the original UUIDs after a warning or entity rename."""
        if not (pair := resolve_entities(self.hass, self._doorbell_pair)):
            raise TargetUnavailable("invalid_pair")
        resolve_preview(self.hass, pair[0])
        if not allow_preview and not _has_webrtc(self.hass, pair[0].entity_id):
            return self.async_show_form(
                step_id="stream",
                data_schema=probatio.Schema({
                    probatio.Optional("allow_preview", default=False): BooleanSelector(),
                }),
            )
        if self._doorbell_entry is None and self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if self._preload_change is not None:
            if not await async_set_preload(self.hass, pair[0].id, self._preload_change):
                return self.async_show_form(step_id="preload_failed", data_schema=probatio.Schema({}))
        if self._doorbell_entry is not None:
            return self.async_update_reload_and_abort(
                self._doorbell_entry, data_updates=self._doorbell_pair, reload_even_if_entry_is_unchanged=False
            )
        return self.async_create_entry(title="UniFi Doorbell", data=self._doorbell_pair)

    async def async_step_preload_failed(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Allow setup to finish even if HA could not confirm the preference."""
        if user_input is None:
            return self.async_show_form(step_id="preload_failed", data_schema=probatio.Schema({}))
        self._preload_change = None
        try:
            return await self._validate_pair(allow_preview=True)
        except TargetUnavailable as err:
            return self.async_abort(reason=str(err))

    async def async_step_stream(
        self, user_input: dict[str, bool] | None = None
    ) -> ConfigFlowResult:
        """Retry discovery or let the user finish before WebRTC becomes available."""
        try:
            return await self._validate_pair(allow_preview=(user_input or {}).get("allow_preview", False))
        except TargetUnavailable as err:
            return self.async_abort(reason=str(err))


class DoorbellOptionsFlow(OptionsFlow):
    """Configure video startup, Companion App notifications and Fully Kiosk."""

    _camera_id: str | None = None
    _preload_initial: bool | None = None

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
        if user_input is None:
            self._camera_id = self.config_entry.data.get(CAMERA_ID)
            self._preload_initial = await async_get_preload(self.hass, self._camera_id) if self._camera_id else None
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
            requested = user_input.get(PRELOAD)
            if (not errors and self._preload_initial is not None and requested is not None
                    and requested != self._preload_initial):
                if (self._camera_id != self.config_entry.data.get(CAMERA_ID)
                        or not await async_set_preload(self.hass, self._camera_id, requested)):
                    errors[PRELOAD] = "preload_failed"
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

        fields = {}
        if self._preload_initial is not None:
            fields[probatio.Required(PRELOAD, default=self._preload_initial)] = BooleanSelector()
        schema = probatio.Schema({
            **fields,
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
