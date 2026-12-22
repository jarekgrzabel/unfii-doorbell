"""Contract checks with the real HA flow, selector, schema and Protect library."""

import asyncio
from importlib.util import find_spec
from types import SimpleNamespace
import unittest
from unittest.mock import patch


@unittest.skipUnless(find_spec("homeassistant"), "Requires Home Assistant Core")
class ConfigFlowTests(unittest.TestCase):
    def test_api_contract(self):
        from homeassistant.components.frontend import add_extra_js_url, remove_extra_js_url
        from uiprotect import ProtectApiClient
        from custom_components.unifi_doorbell import config_flow

        self.assertTrue(callable(add_extra_js_url))
        self.assertTrue(callable(remove_extra_js_url))
        self.assertTrue(callable(ProtectApiClient.create_talkback_session_public))
        flow = config_flow.UniFiDoorbellConfigFlow()
        flow.hass = SimpleNamespace()
        with patch.object(flow, "_async_current_entries", return_value=[]):
            form = asyncio.run(flow.async_step_user())
            self.assertEqual(form["step_id"], "user")
            values = {"camera": "camera.entry", "speaker": "media_player.speaker"}
            self.assertEqual(form["data_schema"](values), values)
            registry = {
                name: SimpleNamespace(id=f"{role}-uuid") for role, name in values.items()
            }
            with (
                patch.object(config_flow.er, "async_get", return_value=SimpleNamespace(async_get=registry.get)),
                patch.object(config_flow, "resolve_entities", return_value=None) as resolve,
            ):
                invalid = asyncio.run(flow.async_step_user(values))
                self.assertEqual(invalid["errors"]["base"], "invalid_pair")
                resolve.return_value = tuple(registry.values())
                result = asyncio.run(flow.async_step_user(values))
                self.assertEqual(result["data"], {"camera_id": "camera-uuid", "speaker_id": "speaker-uuid"})
