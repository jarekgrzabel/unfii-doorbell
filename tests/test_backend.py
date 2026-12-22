"""Offline WebSocket and RTP checks using simulated HA, Protect and sockets.

Run with python3 -B -m unittest discover -s tests -p test_backend.py.
"""

import asyncio
import importlib.util
from pathlib import Path
import struct
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import AsyncMock, MagicMock, patch


def load_component():
    source = Path(__file__).resolve().parents[1] / "custom_components/unifi_doorbell"
    spec = importlib.util.spec_from_file_location("test_doorbell", source / "__init__.py")
    module = importlib.util.module_from_spec(spec)
    identity = lambda value: value
    registry = NS(async_get=lambda hass: hass.registry)
    websocket = NS(websocket_command=lambda _: identity, async_response=identity)
    stubs = {
        "test_doorbell": module,
        "probatio": NS(Required=identity),
        "homeassistant.auth.permissions.const": NS(POLICY_CONTROL="control", POLICY_READ="read"),
        "homeassistant.components": NS(websocket_api=websocket, frontend=MagicMock()),
        "homeassistant.components.http": NS(StaticPathConfig=lambda *args: args),
        "homeassistant.const": NS(EVENT_HOMEASSISTANT_STOP="stop", STATE_UNAVAILABLE="unavailable"),
        "homeassistant.core": NS(callback=identity),
        "homeassistant.helpers": NS(device_registry=registry, entity_registry=registry, config_validation=MagicMock()),
    }
    with patch.dict(sys.modules, stubs):
        spec.loader.exec_module(module)
    return module


app = load_component()
transport = app.transport
SILENCE = "+P/+"
TARGET = NS(codec="opus", url="rtp://192.168.10.2:7004")


def connection():
    return NS(
        user=NS(is_active=True, permissions=NS(check_entity=MagicMock(return_value=True))),
        subscriptions={}, send_result=MagicMock(), send_error=MagicMock(),
    )


class TalkTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.conn = connection()
        self.caller = AsyncMock(return_value=TARGET)
        self.device = NS(model="G4 Doorbell Pro PoE")
        self.api = NS(
            has_public_bootstrap=True,
            create_talkback_session_public=self.caller,
            public_bootstrap=NS(cameras={"id": NS(mac="AABBCCDDEEFF", id="camera-id")}),
        )
        fields = dict(device_id="device", platform="unifiprotect", config_entry_id="config", disabled=False)
        self.camera = NS(id="camera-uuid", entity_id="camera.entry", unique_id="aa:bb:cc:dd:ee:ff_0", **fields)
        self.speaker = NS(id="speaker-uuid", entity_id="media_player.entry", **fields)
        entry = NS(domain="unifiprotect", state=NS(value="loaded"),
                   runtime_data=NS(api=self.api))
        registry = {self.camera.id: self.camera, self.speaker.id: self.speaker, "device": self.device}
        self.entry = MagicMock(data={"camera_id": self.camera.id, "speaker_id": self.speaker.id})
        self.hass = NS(
            config_entries=NS(async_get_entry=lambda _: entry),
            registry=NS(async_get=registry.get),
            data={}, bus=MagicMock(), states=NS(get=lambda _: NS(state="idle")),
        )
        await app.async_setup_entry(self.hass, self.entry)
        self.bridge = self.hass.data[app.DOMAIN]
        self.addCleanup(self.bridge.close)
        self.socket = self.enterContext(patch.object(transport, "socket"))

    async def begin(self):
        await app.start(self.hass, self.conn, {"id": 1, "type": "unifi_doorbell/start", "camera": "camera.entry"})
        return self.bridge.token

    async def test_no_contact_from_status(self):
        app.status(self.hass, self.conn, {"id": 1, "type": "unifi_doorbell/status"})
        self.conn.send_result.assert_called_once_with(1, {"ready": True, "camera": "camera.entry"})
        self.caller.assert_not_called()
        self.socket.socket.assert_not_called()

    async def test_wrong_device_or_permissions(self):
        self.device.model = "G4 Instant"
        self.assertIsNone(await self.begin())
        self.device.model = "G4 Doorbell Pro PoE"
        self.conn.user.permissions.check_entity.side_effect = lambda _, p: p == "read"
        self.assertIsNone(await self.begin())
        self.caller.assert_not_called()

    async def test_rtp_and_stop(self):
        token = await self.begin()
        self.caller.assert_awaited_once_with("camera-id")
        self.assertTrue(token)
        app.send(self.hass, self.conn, {"id": 2, "session": token, "frames": [SILENCE] * 5})
        self.conn.send_result.assert_called_with(2, {"sent": 5})
        sock = self.socket.socket.return_value
        self.assertEqual(sock.sendto.call_count, 5)
        headers = []
        for action in sock.sendto.call_args_list:
            packet, target = action.args
            self.assertEqual(target, ("192.168.10.2", 7004))
            self.assertEqual(packet[12:], b"\xf8\xff\xfe")
            headers.append(struct.unpack("!BBHII", packet[:12]))
        for n, (v, pt, seq, ts, ssrc) in enumerate(headers):
            self.assertEqual((v, pt), (128, 97))
            self.assertEqual(seq, (headers[0][2] + n) % 65536)
            self.assertEqual(ts, (headers[0][3] + 960 * n) % 2**32)
            self.assertEqual(ssrc, headers[0][4])
        app.stop(self.hass, self.conn, {"id": 3, "session": token})
        sock.close.assert_called_once()
        self.assertIsNone(self.bridge.owner)
        self.assertFalse(self.conn.subscriptions)

    async def test_invalid_audio(self):
        for frames in ([], [SILENCE]*6, ["!!!!"], [None], ["AA=="], [SILENCE, "!!!!"], ["A"*1708]):
            token = await self.begin()
            app.send(self.hass, self.conn, {"id": 2, "session": token, "frames": frames})
            self.assertIsNone(self.bridge.owner)
        self.socket.socket.return_value.sendto.assert_not_called()

    async def test_bad_destination(self):
        for url in ("rtp://127.0.0.1:7004", "rtp://8.8.8.8:7004", "rtp://239.1.1.1:7004",
                    "rtp://192.168.1.255:7004", "rtp://user@192.168.1.1:7004",
                    "rtp://localhost:7004", "udp://10.1.1.1:7004", "rtp://10.1.1.1:80"):
            self.caller.return_value = NS(url=url, codec="opus")
            self.assertIsNone(await self.begin())
        self.caller.return_value = NS(url=TARGET.url, codec="aac")
        self.assertIsNone(await self.begin())
        self.socket.socket.assert_not_called()

    async def test_connection_binding_and_disconnect(self):
        token = await self.begin()
        other = connection()
        await app.start(self.hass, other, {"id": 1, "type": "unifi_doorbell/start", "camera": "camera.entry"})
        self.caller.assert_awaited_once()
        app.send(self.hass, other, {"id": 2, "session": token, "frames": [SILENCE]})
        app.stop(self.hass, other, {"id": 3, "session": token})
        app.stop(self.hass, self.conn, {"id": 4, "session": "bad-token"})
        self.assertTrue(self.bridge.owns(self.conn, token))
        self.socket.socket.return_value.sendto.assert_not_called()
        self.conn.subscriptions.popitem()[1]()
        self.socket.socket.return_value.close.assert_called_once()
        self.assertIsNone(self.bridge.owner)

    async def test_disconnect_pending(self):
        wait = asyncio.Event()
        async def pending(_):
            await wait.wait()
            return TARGET
        self.caller.side_effect = pending
        task = asyncio.create_task(self.begin())
        await asyncio.sleep(0)
        self.conn.subscriptions.popitem()[1]()
        wait.set()
        self.assertIsNone(await task)
        self.socket.socket.assert_not_called()

    async def test_idle_deadline_unload(self):
        with patch.object(app, "IDLE_TIMEOUT", 0.015):
            await self.begin()
            await asyncio.sleep(0.035)
            self.assertIsNone(self.bridge.owner)
        with patch.object(app, "MAX_DURATION", 0.015):
            await self.begin()
            await asyncio.sleep(0.035)
            self.assertIsNone(self.bridge.owner)
        await self.begin()
        await app.async_unload_entry(self.hass, self.entry)
        self.assertIsNone(self.bridge.owner)
        self.assertEqual(self.socket.socket.return_value.close.call_count, 3)

    async def test_protect_error_not_exposed(self):
        self.caller.side_effect = RuntimeError("redact_me")
        self.assertIsNone(await self.begin())
        self.assertNotIn("redact_me", str(self.conn.send_error.call_args))

    async def test_old_dashboard_cannot_redirect_audio(self):
        self.camera.entity_id = "camera.renamed"
        self.assertIsNone(await self.begin())
        self.conn.send_error.assert_called_once_with(1, "camera_changed", unittest.mock.ANY)
        self.caller.assert_not_called()
        app.status(self.hass, self.conn, {"id": 2, "type": "unifi_doorbell/status"})
        self.conn.send_result.assert_called_once_with(2, {"ready": True, "camera": "camera.renamed"})

    async def test_speaker_pairing(self):
        for field, value in (("disabled", True), ("device_id", "other"),
                             ("platform", "other"), ("entity_id", "camera.fake"),
                             ("config_entry_id", "other"), ("id", "replacement")):
            with patch.object(self.speaker, field, value):
                self.assertIsNone(await self.begin(), field)
        self.caller.assert_not_called()

    async def test_unavailable_protect(self):
        self.api.has_public_bootstrap = False
        self.assertIsNone(await self.begin())
        self.caller.assert_not_called()

    async def test_permission_revoked_during_call(self):
        token = await self.begin()
        self.conn.user.permissions.check_entity.return_value = False
        app.send(self.hass, self.conn, {"id": 2, "session": token, "frames": [SILENCE]})
        self.assertIsNone(self.bridge.owner)
        self.socket.socket.return_value.sendto.assert_not_called()

    async def test_unload_during_call_setup(self):
        async def changed(_):
            await app.async_unload_entry(self.hass, self.entry)
            return TARGET
        self.caller.side_effect = changed
        self.assertIsNone(await self.begin())
        self.socket.socket.assert_not_called()

    async def test_bundled_card_lifecycle(self):
        self.hass.http = NS(async_register_static_paths=AsyncMock())
        app.ws.async_register_command = MagicMock()
        await app.async_setup(self.hass, {})
        paths = self.hass.http.async_register_static_paths.await_args.args[0]
        self.assertEqual(len(paths), 1)
        url, path, cache = paths[0]
        self.assertEqual(url, "/unifi_doorbell")
        self.assertFalse(cache)
        self.assertTrue((Path(path) / "unifi-doorbell.js").is_file())
        self.assertEqual(app.ws.async_register_command.call_count, 4)
        app.frontend.add_extra_js_url.assert_called_with(self.hass, app.CARD_URL)
        await app.async_unload_entry(self.hass, self.entry)
        app.frontend.remove_extra_js_url.assert_called_with(self.hass, app.CARD_URL)
        self.assertNotIn(app.DOMAIN, self.hass.data)
