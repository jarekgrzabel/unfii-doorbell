"""Contract checks with the real HA flow, selector, schema and Protect library."""

import asyncio
from importlib.util import find_spec
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch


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


@unittest.skipUnless(find_spec("homeassistant"), "Requires Home Assistant Core")
class RegistrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_ha_websocket_and_module_registration(self):
        from homeassistant.components import frontend, websocket_api
        from custom_components import unifi_doorbell as doorbell

        urls = set()
        hass = SimpleNamespace(
            data={frontend.DATA_EXTRA_MODULE_URL: urls},
            http=SimpleNamespace(async_register_static_paths=AsyncMock()),
            bus=MagicMock(),
            verify_event_loop_thread=MagicMock(),
            async_add_executor_job=asyncio.to_thread,
            states=SimpleNamespace(async_entity_ids=lambda domains: []),
        )
        entry = MagicMock(data={})
        self.assertTrue(await doorbell.async_setup(hass, {}))
        self.assertTrue(await doorbell.async_setup_entry(hass, entry))
        url = hass.data[doorbell.DOMAIN].card_url
        self.assertEqual(urls, {url})
        handlers = hass.data[websocket_api.DOMAIN]
        self.assertEqual(set(handlers), {f"unifi_doorbell/{cmd}" for cmd in
                                        ("status", "subscribe", "start", "send", "stop")})
        msg = {"id": 1, "type": "unifi_doorbell/start", "camera": "camera.entry"}
        self.assertEqual(handlers[msg["type"]][1](msg), msg)
        for source in ("phone", "tablet", "browser"):
            start = {**msg, "source": source}
            self.assertEqual(handlers[msg["type"]][1](start), start)
        self.assertTrue(await doorbell.async_unload_entry(hass, entry))
        self.assertFalse(urls)
        self.assertTrue(await doorbell.async_setup_entry(hass, entry))
        self.assertEqual(urls, {url})
        self.assertEqual(hass.http.async_register_static_paths.await_count, 1)
        self.assertTrue(await doorbell.async_unload_entry(hass, entry))
