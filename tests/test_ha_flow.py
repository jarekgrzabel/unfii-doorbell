"""Contract checks with the real HA flow, selector, schema and Protect library."""

import asyncio
from importlib.util import find_spec
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch


@unittest.skipUnless(find_spec("homeassistant"), "Requires Home Assistant Core")
class ConfigFlowTests(unittest.TestCase):
    def setUp(self):
        from custom_components.unifi_doorbell import config_flow as cf
        self.cf = cf
        self.flow = cf.UniFiDoorbellConfigFlow()
        self.api = SimpleNamespace(
            has_public_bootstrap=True,
            public_bootstrap=SimpleNamespace(cameras={"id": SimpleNamespace(mac="AABBCCDDEEFF", id="id")}),
            create_talkback_session_public=AsyncMock(),
        )
        self.entry = SimpleNamespace(
            entry_id="protect", domain="unifiprotect", state=SimpleNamespace(value="loaded"),
            runtime_data=SimpleNamespace(api=self.api),
        )
        self.flow.hass = SimpleNamespace(
            config_entries=SimpleNamespace(
                async_entries=MagicMock(return_value=[self.entry]),
                async_get_entry=MagicMock(return_value=self.entry),
            ),
            states=SimpleNamespace(get=lambda _: SimpleNamespace(state="idle")),
        )
        self.values = {"camera": "camera.entry", "speaker": "media_player.speaker"}
        self.data = {"camera_id": "camera-uuid", "speaker_id": "speaker-uuid"}
        self.entities = [
            SimpleNamespace(
                id=f"{role}-uuid", entity_id=name, device_id="bell", config_entry_id="protect",
                platform="unifiprotect", disabled=False, unique_id="aa:bb:cc:dd:ee:ff_0",
            )
            for role, name in self.values.items()
        ]
        registry = {key: obj for obj in self.entities for key in (obj.id, obj.entity_id)}
        self.device = SimpleNamespace(model="G4 Doorbell Pro PoE")
        self.caps = SimpleNamespace(frontend_stream_types={cf.StreamType.WEB_RTC}, two_way_audio=False)
        self.enterContext(patch.object(self.flow, "_async_current_entries", return_value=[]))
        self.enterContext(patch.object(cf.er, "async_get", return_value=SimpleNamespace(async_get=registry.get)))
        self.enterContext(patch.object(cf.er, "async_entries_for_config_entry", return_value=self.entities))
        self.enterContext(patch.object(cf.dr, "async_get",
                                       return_value=SimpleNamespace(async_get=lambda _: self.device)))
        self.enterContext(patch.object(cf, "get_camera_from_entity_id",
                                       return_value=SimpleNamespace(camera_capabilities=self.caps)))

    def tearDown(self):
        self.api.create_talkback_session_public.assert_not_called()

    def test_api_contract(self):
        from homeassistant.components.frontend import add_extra_js_url, remove_extra_js_url
        from uiprotect import ProtectApiClient

        self.assertTrue(callable(add_extra_js_url))
        self.assertTrue(callable(remove_extra_js_url))
        self.assertTrue(callable(ProtectApiClient.create_talkback_session_public))
        form = asyncio.run(self.flow.async_step_user())
        self.assertEqual(form["step_id"], "user")
        self.assertEqual(form["data_schema"](self.values), self.values)
        result = asyncio.run(self.flow.async_step_user(self.values))
        self.assertEqual(result["data"], self.data)

    def test_setup_errors(self):
        with patch.object(self.flow.hass.config_entries, "async_entries", return_value=[]):
            self.assertEqual(asyncio.run(self.flow.async_step_user())["reason"], "protect_missing")
        with patch.object(self.entry.state, "value", "setup_retry"):
            self.assertEqual(asyncio.run(self.flow.async_step_user())["reason"], "protect_unavailable")
        with patch.object(self.device, "model", "Other"):
            self.assertEqual(asyncio.run(self.flow.async_step_user())["reason"], "unsupported_device")
        with patch.object(self.entities[1], "disabled", True):
            self.assertEqual(asyncio.run(self.flow.async_step_user())["reason"], "entities_missing")
        with patch.object(self.api, "has_public_bootstrap", False):
            result = asyncio.run(self.flow.async_step_user(self.values))
            self.assertEqual(result["errors"]["base"], "api_unavailable")
        with patch.object(self.api, "create_talkback_session_public", None):
            result = asyncio.run(self.flow.async_step_user(self.values))
            self.assertEqual(result["errors"]["base"], "talkback_missing")
        with patch.object(self.cf, "resolve_entities", return_value=None):
            result = asyncio.run(self.flow.async_step_user(self.values))
            self.assertEqual(result["errors"]["base"], "invalid_pair")

    def test_preview_warning_retry_then_webrtc(self):
        self.caps.frontend_stream_types = {self.cf.StreamType.HLS}
        warning = asyncio.run(self.flow.async_step_user(self.values))
        self.assertEqual(warning["step_id"], "stream")
        self.assertFalse(warning["data_schema"]({})["allow_preview"])
        self.assertEqual(asyncio.run(self.flow.async_step_stream({}))["step_id"], "stream")
        self.caps.frontend_stream_types.add(self.cf.StreamType.WEB_RTC)
        self.assertEqual(asyncio.run(self.flow.async_step_stream({}))["data"], self.data)

    def test_preview_does_not_bypass_pairing_or_reconfigure(self):
        self.caps.frontend_stream_types = set()
        self.assertEqual(asyncio.run(self.flow.async_step_user(self.values))["step_id"], "stream")
        with patch.object(self.entities[1], "device_id", "other"):
            result = asyncio.run(self.flow.async_step_stream({"allow_preview": True}))
            self.assertEqual(result["reason"], "invalid_pair")
        entry = SimpleNamespace(data=self.data)
        with (
            patch.object(self.flow, "_get_reconfigure_entry", return_value=entry),
            patch.object(self.flow, "async_update_reload_and_abort", return_value={}) as update,
        ):
            form = asyncio.run(self.flow.async_step_reconfigure())
            self.assertEqual(form["step_id"], "reconfigure")
            warning = asyncio.run(self.flow.async_step_reconfigure(self.values))
            self.assertEqual(warning["step_id"], "stream")
            update.assert_not_called()
            asyncio.run(self.flow.async_step_stream({"allow_preview": True}))
            update.assert_called_once_with(entry, data_updates=self.data, reload_even_if_entry_is_unchanged=False)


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
