"""Configure one UniFi Doorbell using entities from the Protect integration."""

from __future__ import annotations

from typing import TYPE_CHECKING

import probatio

from homeassistant.config_entries import ConfigFlow
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig

from .const import DOMAIN
from .targets import CAMERA_ID, PROTECT, SPEAKER_ID, resolve_entities

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry, ConfigFlowResult

_SCHEMA = probatio.Schema(
    {
        probatio.Required("camera"): EntitySelector(
            EntitySelectorConfig(filter={"domain": "camera", "integration": PROTECT})
        ),
        probatio.Required("speaker"): EntitySelector(
            EntitySelectorConfig(
                filter={"domain": "media_player", "integration": PROTECT}
            )
        ),
    }
)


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
        errors: dict[str, str] = {}
        suggestions = user_input
        if user_input is not None:
            registry = er.async_get(self.hass)
            camera = registry.async_get(user_input["camera"])
            speaker = registry.async_get(user_input["speaker"])
            if camera and speaker:
                data = {CAMERA_ID: camera.id, SPEAKER_ID: speaker.id}
                if resolve_entities(self.hass, data):
                    if entry is not None:
                        return self.async_update_reload_and_abort(
                            entry,
                            data_updates=data,
                            reload_even_if_entry_is_unchanged=False,
                        )
                    return self.async_create_entry(title="UniFi Doorbell", data=data)
            errors["base"] = "invalid_pair"
        elif entry is not None and (pair := resolve_entities(self.hass, entry.data)):
            suggestions = {"camera": pair[0].entity_id, "speaker": pair[1].entity_id}

        return self.async_show_form(
            step_id="user" if entry is None else "reconfigure",
            data_schema=self.add_suggested_values_to_schema(_SCHEMA, suggestions),
            errors=errors,
        )
