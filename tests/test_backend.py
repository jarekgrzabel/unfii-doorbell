"""Offline WebSocket and RTP checks using simulated HA, Protect and sockets.

Run with python3 -B -m unittest discover -s tests -p test_backend.py.
"""

import asyncio
from datetime import datetime, timedelta, timezone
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
    registry = NS(
        async_get=lambda hass: hass.registry,
        async_entries_for_device=lambda registry, device_id: [
            entity for entity in registry.entries if entity.device_id == device_id
        ],
    )
    websocket = NS(websocket_command=lambda _: identity, async_response=identity)
    stubs = {
        "test_doorbell": module,
        "probatio": NS(Required=identity, Optional=identity, In=identity),
        "homeassistant.auth.permissions.const": NS(POLICY_CONTROL="control", POLICY_READ="read"),
        "homeassistant.components": NS(websocket_api=websocket, frontend=MagicMock()),
        "homeassistant.components.http": NS(StaticPathConfig=lambda *args: args),
        "homeassistant.const": NS(EVENT_HOMEASSISTANT_STOP="stop", STATE_UNAVAILABLE="unavailable"),
        "homeassistant.core": NS(callback=identity),
        "homeassistant.helpers": NS(device_registry=registry, entity_registry=registry, config_validation=MagicMock()),
        "homeassistant.helpers.dispatcher": NS(
            async_dispatcher_connect=lambda hass, signal, cb: hass.listen(cb),
            async_dispatcher_send=lambda hass, signal: [cb() for cb in list(hass.viewers)],
        ),
        "homeassistant.helpers.event": NS(
            TrackStates=NS, async_track_state_change_filtered=lambda hass, track, cb: hass.watch(track, cb)
        ),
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
        user=NS(name="Alex Example", is_active=True, permissions=NS(check_entity=MagicMock(return_value=True))),
        subscriptions={}, send_result=MagicMock(), send_error=MagicMock(), send_event=MagicMock(),
    )


class TalkTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.conn = connection()
        self.caller = AsyncMock(return_value=TARGET)
        self.device = NS(model="G4 Doorbell Pro PoE")
        self.public = NS(mac="AABBCCDDEEFF", id="camera-id")
        self.api = NS(
            has_public_bootstrap=True,
            create_talkback_session_public=self.caller,
            public_bootstrap=NS(cameras={self.public.id: self.public}),
        )
        fields = dict(device_id="device", platform="unifiprotect", config_entry_id="config", disabled=False)
        self.camera = NS(id="camera-uuid", entity_id="camera.entry", unique_id="aa:bb:cc:dd:ee:ff_0", **fields)
        self.speaker = NS(id="speaker-uuid", entity_id="media_player.entry", **fields)
        entry = NS(domain="unifiprotect", state=NS(value="loaded"),
                   runtime_data=NS(api=self.api))
        self.ring = NS(entity_id="event.bell", translation_key="doorbell", **fields)
        registry = {self.camera.id: self.camera, self.speaker.id: self.speaker, "device": self.device,
                    self.ring.entity_id: self.ring}
        self.entry = MagicMock(entry_id="bell", options={},
                               data={"camera_id": self.camera.id, "speaker_id": self.speaker.id})
        self.hass = NS(
            config_entries=NS(async_get_entry=lambda _: entry),
            registry=NS(async_get=registry.get, entries=[self.camera, self.speaker, self.ring]),
            data={}, bus=MagicMock(), states=NS(get=lambda _: NS(state="idle")), viewers=[],
            listen=self.listen, watch=self.watch, async_add_executor_job=asyncio.to_thread,
        )
        await app.async_setup_entry(self.hass, self.entry)
        self.bridge = self.hass.data[app.DOMAIN]
        self.addCleanup(self.bridge.calls.shutdown)
        self.addCleanup(self.bridge.close)
        self.socket = self.enterContext(patch.object(transport, "socket"))

    def listen(self, cb):
        self.hass.viewers.append(cb)
        return lambda: self.hass.viewers.remove(cb)

    def watch(self, track, cb):
        self.assertEqual(track.domains, {"event"})
        self.press = cb
        return NS(async_remove=MagicMock())

    def ring_event(self, age=0, kind="ring"):
        stamp = datetime.now(timezone.utc) - timedelta(seconds=age)
        state = NS(entity_id=self.ring.entity_id, state=stamp.isoformat(),
                   attributes={"event_type": kind, "event_id": "event-uuid"})
        return NS(data={"new_state": state, "old_state": NS(state="unknown")})

    async def begin(self, **kwargs):
        await app.start(self.hass, self.conn, {"id": 1, "type": "unifi_doorbell/start",
                                              "camera": "camera.entry", **kwargs})
        return self.bridge.token

    def enable_push(self, **options):
        self.entry.options = {
            "notify_services": ["mobile_app_one", "mobile_app_two"],
            "dashboard_path": "/lovelace/doorbell",
            "notify_image": True, "notify_language": "pl", **options,
        }
        self.hass.services = NS(has_service=MagicMock(return_value=True), async_call=AsyncMock())
        self.entry.async_create_background_task.side_effect = (
            lambda hass, coro, name, **kwargs: asyncio.create_task(coro)
        )
        self.addCleanup(self.bridge.notifications.shutdown)
        return self.hass.services.async_call

    async def delivered(self):
        await asyncio.gather(*self.bridge.notifications._workers.values())
        return [call.args[2] for call in self.hass.services.async_call.await_args_list]

    async def test_smart_notifications_on_both_phones(self):
        push = self.enable_push()
        self.press(self.ring_event())
        self.press(self.ring_event())
        second = self.ring_event()
        second.data["new_state"].attributes["event_id"] = "new-press"
        self.press(second)
        initial = await self.delivered()
        self.assertEqual(len(initial), 2)
        self.assertEqual({c.args[1] for c in push.await_args_list}, {"mobile_app_one", "mobile_app_two"})
        for item in initial:
            data = item["data"]
            self.assertEqual(data["entity_id"], "camera.entry")
            self.assertEqual(data["image"], "/api/camera_proxy/camera.entry")
            self.assertEqual([a["title"] for a in data["actions"]], ["Odbierz", "Podgląd"])
            self.assertEqual([a["uri"] for a in data["actions"]],
                             [f"/lovelace/doorbell?unifi_doorbell={k}" for k in ("answer", "preview")])
            self.assertTrue(all(a["action"] == "URI" and a["authenticationRequired"]
                                for a in data["actions"]))
            self.assertEqual(data["url"], data["actions"][1]["uri"])
            self.assertEqual(data["ttl"], 45)
            self.assertTrue(data["apns_headers"]["apns-expiration"].isdecimal())
        self.caller.assert_not_called()
        token = await self.begin(source="tablet")
        self.assertEqual(len(await self.delivered()), 2)
        for _ in range(2):
            app.send(self.hass, self.conn, {"id": 2, "session": token, "frames": [SILENCE]})
        active = (await self.delivered())[2:]
        self.assertEqual(len(active), 2)
        for item in active:
            self.assertIn("Alex", item["message"])
            self.assertNotIn("Example", item["message"])
            self.assertEqual(item["data"]["push"]["sound"], "none")
            self.assertEqual([a["title"] for a in item["data"]["actions"]], ["Podgląd"])
        app.stop(self.hass, self.conn, {"id": 3, "session": token})
        all_messages = await self.delivered()
        self.assertEqual(len(all_messages), 6)
        self.assertEqual(len({m["data"]["tag"] for m in all_messages}), 1)
        for item in all_messages[4:]:
            self.assertNotIn("Alex", str(item))
            self.assertNotIn("image", item["data"])
            self.assertEqual(item["message"], "Rozmowa zakończona.")
        self.assertNotIn(token, repr(all_messages))
        self.assertFalse(any(c.args[0] != "notify" for c in push.await_args_list))

    async def test_push_is_opt_in_and_manual_calls_stay_private(self):
        self.press(self.ring_event())
        self.entry.async_create_background_task.assert_not_called()
        self.bridge.calls._expire()
        push = self.enable_push(live_services=["mobile_app_one"])
        token = await self.begin(source="phone")
        app.send(self.hass, self.conn, {"id": 2, "session": token, "frames": [SILENCE]})
        app.stop(self.hass, self.conn, {"id": 3, "session": token})
        self.press(self.ring_event(kind="motion"))
        await self.delivered()
        push.assert_not_awaited()

    async def test_live_activities_ring_answer_and_disconnect(self):
        phones = ["mobile_app_one", "mobile_app_two"]
        push = self.enable_push(live_services=phones)
        self.enterContext(patch.object(app.notifications, "_REGISTRATION_GRACE", 0))
        self.press(self.ring_event())
        self.press(self.ring_event())
        self.assertEqual(len(await self.delivered()), 4)
        token = await self.begin(source="tablet")
        self.assertEqual(len(await self.delivered()), 4)
        for _ in range(2):
            app.send(self.hass, self.conn, {"id": 2, "session": token, "frames": [SILENCE]})
        answered_at = self.bridge.calls.snapshot()["answered_at"]
        self.assertEqual(len(await self.delivered()), 8)
        self.conn.subscriptions[(app.DOMAIN, token)]()
        self.assertEqual(len(await self.delivered()), 12)

        for phone in phones:
            items = [c.args[2] for c in push.await_args_list if c.args[1] == phone]
            self.assertTrue(all("actions" not in p["data"] for p in items))
            self.assertNotIn(token, repr(items))
            self.assertNotIn("Example", repr(items))
            ring, active, end = [p for p in items if p["data"].get("live_update")
                                  or p["message"] == "clear_notification"]
            tag = ring["data"]["tag"]
            self.assertLessEqual(len(tag), 64)
            self.assertEqual(active["data"]["tag"], tag)
            self.assertEqual(ring["title"], active["title"])
            self.assertEqual(ring["data"]["url"], "/lovelace/doorbell?unifi_doorbell=answer")
            for key in ("chronometer", "when", "when_relative", "progress", "image", "entity_id"):
                self.assertNotIn(key, ring["data"])
            self.assertNotIn("Alex", str(ring))
            self.assertEqual(active["data"]["critical_text"], "Alex")
            self.assertTrue(active["data"]["chronometer"])
            self.assertTrue(active["data"]["silent"])
            self.assertEqual(active["data"]["when"], int(answered_at))
            self.assertFalse(active["data"].get("when_relative"))
            self.assertEqual(active["data"]["url"], "/lovelace/doorbell?unifi_doorbell=preview")
            self.assertEqual(end, {"message": "clear_notification", "data": {"tag": tag}})
            regular = [p for p in items if p["data"]["tag"] != tag]
            self.assertEqual(len(regular), 3)
            self.assertEqual(len({p["data"]["tag"] for p in regular}), 1)
            self.assertEqual(regular[0]["data"]["entity_id"], "camera.entry")
            self.assertEqual(regular[0]["data"]["url"], ring["data"]["url"])
            self.assertIn("Alex", regular[1]["message"])
            self.assertNotIn("Alex", str(regular[2]))

    async def test_live_selection_cannot_add_recipients_and_missed_ring_clears(self):
        push = self.enable_push(notify_language="en", live_services=["mobile_app_one", "mobile_app_unknown"])
        self.enterContext(patch.object(app.notifications, "_REGISTRATION_GRACE", 0))
        self.press(self.ring_event())
        self.assertEqual(len(await self.delivered()), 3)
        self.bridge.calls._expire()
        self.assertEqual(len(await self.delivered()), 6)
        self.assertEqual({c.args[1] for c in push.await_args_list}, {"mobile_app_one", "mobile_app_two"})
        first = [c.args[2] for c in push.await_args_list if c.args[1] == "mobile_app_one"]
        second = [c.args[2] for c in push.await_args_list if c.args[1] == "mobile_app_two"]
        self.assertEqual(len(second), 2)
        self.assertEqual(second[0]["data"]["actions"][0]["title"], "Answer")
        self.assertTrue(all("actions" not in p["data"] for p in first))
        self.assertEqual(sum(p["message"] == "clear_notification" for p in first), 1)
        self.assertTrue(any("Missed" in p["message"] for p in first))
        self.assertNotIn("chronometer", repr(first))
        self.caller.assert_not_called()

    async def test_fast_hangup_skips_stale_live_update(self):
        self.enable_push(notify_services=["mobile_app_one"], live_services=["mobile_app_one"])
        self.enterContext(patch.object(app.notifications, "_REGISTRATION_GRACE", 0.1))
        self.press(self.ring_event())
        await self.delivered()
        token = await self.begin()
        app.send(self.hass, self.conn, {"id": 2, "session": token, "frames": [SILENCE]})
        await asyncio.sleep(0)
        app.stop(self.hass, self.conn, {"id": 3, "session": token})
        messages = await self.delivered()
        self.assertFalse(any("chronometer" in m["data"] for m in messages))
        self.assertEqual(sum(m["message"] == "clear_notification" for m in messages), 1)

    async def test_live_clear_even_if_doorbell_disappears_or_phone_disabled(self):
        self.enable_push(live_services=["mobile_app_one", "mobile_app_two"])
        self.enterContext(patch.object(app.notifications, "_REGISTRATION_GRACE", 0))
        self.press(self.ring_event())
        await self.delivered()
        self.entry.options = {}
        self.camera.disabled = True
        self.bridge.calls._expire()
        updates = (await self.delivered())[4:]
        self.assertEqual(len(updates), 2)
        self.assertTrue(all(p["message"] == "clear_notification" for p in updates))

    async def test_live_cleanup_on_unload(self):
        self.enable_push(live_services=["mobile_app_one"])
        self.press(self.ring_event())
        initial = await self.delivered()
        tag, = [p["data"]["tag"] for p in initial if p["data"].get("live_update")]
        await app.async_unload_entry(self.hass, self.entry)
        self.assertEqual((await self.delivered())[-1], {"message": "clear_notification", "data": {"tag": tag}})

    async def test_missing_service_no_photo_call_failure_and_timeout(self):
        self.enable_push(notify_language="en", notify_image=False,
                         notify_services=["mobile_app_one", "mobile_app_one", "mobile_app_lost", "email"])
        self.hass.services.has_service.side_effect = lambda domain, service: service != "mobile_app_lost"
        with self.assertLogs("test_doorbell.notifications", level="WARNING"):
            self.press(self.ring_event())
            ringing, = await self.delivered()
        self.assertNotIn("entity_id", ringing["data"])
        self.assertNotIn("image", ringing["data"])
        self.assertEqual(ringing["data"]["actions"][0]["title"], "Answer")
        self.caller.side_effect = OSError()
        await self.begin()
        self.assertEqual(len(await self.delivered()), 1)
        self.entry.options["notify_services"] = ["mobile_app_one"]
        self.bridge.calls._expire()
        first, missed = await self.delivered()
        self.assertIn("Missed", missed["message"])
        self.assertEqual(first["data"]["tag"], missed["data"]["tag"])
        self.assertNotIn("Answer", repr(missed))

    async def test_one_phone_cannot_delay_another_or_replay_stale_status(self):
        push = self.enable_push()
        release = asyncio.Event()
        messages = {"mobile_app_one": [], "mobile_app_two": []}

        async def hold_first(domain, service, payload, **kwargs):
            if service == "mobile_app_one":
                await release.wait()
            messages[service].append(payload["message"])

        push.side_effect = hold_first
        self.press(self.ring_event())
        await asyncio.sleep(0)
        self.assertEqual(len(messages["mobile_app_two"]), 1)
        token = await self.begin()
        app.send(self.hass, self.conn, {"id": 2, "session": token, "frames": [SILENCE]})
        await asyncio.sleep(0)
        app.stop(self.hass, self.conn, {"id": 3, "session": token})
        release.set()
        await self.delivered()
        self.assertEqual(len(messages["mobile_app_two"]), 3)
        self.assertEqual(len(messages["mobile_app_one"]), 2)
        self.assertNotIn("Alex", repr(messages["mobile_app_one"]))
        self.assertEqual(messages["mobile_app_one"][-1], messages["mobile_app_two"][-1])

    async def test_disable_and_unload_stop_delivery(self):
        push = self.enable_push()
        self.press(self.ring_event())
        self.entry.options = {}
        await self.delivered()
        push.assert_not_awaited()
        self.bridge.calls._expire()
        push = self.enable_push()
        other = self.ring_event()
        other.data["new_state"].attributes["event_id"] = "another"
        self.press(other)
        await app.async_unload_entry(self.hass, self.entry)
        await asyncio.sleep(0)
        push.assert_not_awaited()

    async def test_notification_errors_private_and_isolated(self):
        push = self.enable_push()
        push.side_effect = OSError("private push token")
        with self.assertLogs("test_doorbell.notifications", level="WARNING") as logs:
            self.press(self.ring_event())
            await self.delivered()
        self.assertEqual(push.await_count, 2)
        self.assertNotIn("private push token", repr(logs.output))
        self.assertEqual(self.bridge.calls.snapshot()["state"], "ringing")
        self.assertIsNotNone(await self.begin())

    def test_notification_links_are_local(self):
        valid = app.notifications.valid_dashboard_path
        for path in ("/lovelace/0", "/my-doorbell/live_1", "/entry/"):
            self.assertTrue(valid(path))
        for path in ("", None, "//bad", "https://bad", "/admin?x", "/api/webhook", "/a#b",
                     "/local/files", "/foo/%2f", "/foo/..", "/a//b", "/data\\evil", "/x\ny"):
            self.assertFalse(valid(path))

    async def test_no_contact_from_status(self):
        app.status(self.hass, self.conn, {"id": 1, "type": "unifi_doorbell/status"})
        self.conn.send_result.assert_called_once_with(1, {"ready": True, "camera": "camera.entry",
            "capabilities": {"microphone": None, "speaker": True, "talkback": True, "ring": True},
            "version": app.VERSION, "talkback_api": True, "call": self.bridge.calls.snapshot()})
        self.caller.assert_not_called()
        self.socket.socket.assert_not_called()

    def status_data(self):
        self.conn.send_result.reset_mock()
        app.status(self.hass, self.conn, {"id": 11})
        self.conn.send_result.assert_called_once()
        return self.conn.send_result.call_args.args[1]

    async def test_model_never_decides_capabilities(self):
        self.public.feature_flags = NS(has_speaker=True, has_mic=True)
        enabled = {"speaker": True, "talkback": True, "ring": True, "microphone": True}
        for model in ("G4 Doorbell Pro", "UVC G4 Doorbell Pro", "Other", None):
            with self.subTest(model=model), patch.object(self.device, "model", model):
                self.assertEqual(self.status_data()["capabilities"], enabled)
        del self.device.model
        self.assertEqual(self.status_data()["capabilities"], enabled)
        self.caller.assert_not_called()
        self.assertIsNotNone(await self.begin())
        self.caller.assert_awaited_once_with(self.public.id)

    async def test_reported_and_absent_flags_are_distinct(self):
        flags = self.public.feature_flags = NS(has_mic=False, has_speaker=False, model_fields_set=set())
        self.assertEqual(self.status_data()["capabilities"], {
            "speaker": True, "talkback": True, "ring": True, "microphone": None,
        })
        flags.model_fields_set.add("has_mic")
        self.assertIs(self.status_data()["capabilities"]["microphone"], False)
        self.assertTrue(self.status_data()["ready"])
        flags.model_fields_set.add("has_speaker")
        result = self.status_data()
        self.assertTrue(result["talkback_api"])
        self.assertFalse(result["ready"])
        self.assertFalse(result["capabilities"]["speaker"])
        self.assertIsNone(await self.begin())
        self.caller.assert_not_called()

    async def test_camera_only_cannot_transmit_even_if_a_speaker_exists(self):
        self.conn.user.permissions.check_entity.side_effect = lambda _, p: p == "read"
        for speaker_id in ("", None):
            self.entry.data["speaker_id"] = speaker_id
            result = self.status_data()
            self.assertFalse(result["ready"])
            self.assertFalse(result["capabilities"]["speaker"])
            self.assertTrue(result["capabilities"]["ring"])
            self.assertIsNone(await self.begin())
        self.entry.data.pop("speaker_id")
        app.subscribe(self.hass, self.conn, {"id": 5})
        self.press(self.ring_event())
        self.assertEqual(self.conn.send_event.call_args.args[1]["state"], "ringing")
        self.assertIsNone(await self.begin())
        self.assertIsNone(self.bridge.owner)
        self.caller.assert_not_called()
        self.socket.socket.assert_not_called()

    async def test_preview_alerts_never_offer_answer(self):
        self.entry.data["speaker_id"] = ""
        self.enable_push(live_services=["mobile_app_one"])
        self.press(self.ring_event())
        alerts = await self.delivered()
        self.assertEqual(len(alerts), 3)
        self.assertNotIn("Odbierz", repr(alerts))
        for alert in alerts:
            data = alert["data"]
            self.assertTrue(data["url"].endswith("=preview"))
            if "actions" in data:
                self.assertEqual([a["title"] for a in data["actions"]], ["Podgląd"])
        self.caller.assert_not_called()

    async def test_manual_intercom_without_ring_and_detection_after_rename(self):
        self.ring.translation_key = "motion"
        self.assertFalse(self.status_data()["capabilities"]["ring"])
        self.press(self.ring_event(kind="motion"))
        self.assertEqual(self.bridge.calls.snapshot()["state"], "idle")
        self.assertIsNotNone(await self.begin())
        self.bridge.close()
        self.ring.entity_id = "event.renamed"
        attributes = {"event_types": ["ring"]}
        with patch.object(self.hass.states, "get", return_value=NS(state="unknown", attributes=attributes)):
            self.assertTrue(self.status_data()["capabilities"]["ring"])
            for field, value in (("device_id", "other"), ("config_entry_id", "other"),
                                 ("platform", "other"), ("disabled", True)):
                with patch.object(self.ring, field, value):
                    self.assertFalse(self.status_data()["capabilities"]["ring"])

    async def test_video_survives_unavailable_speaker_and_unmatched_public_camera(self):
        def verify_preview():
            result = self.status_data()
            self.assertEqual(result["camera"], "camera.entry")
            self.assertFalse(result["ready"])
            self.assertFalse(result["capabilities"]["talkback"])

        with patch.object(self.hass.states, "get", side_effect=lambda entity_id:
                          NS(state="unavailable" if entity_id == self.speaker.entity_id else "idle")):
            verify_preview()
            self.assertIsNone(await self.begin())
        with patch.object(self.api, "has_public_bootstrap", False):
            verify_preview()
        for uid in ("bad_mac", "001122334455_0"):
            with patch.object(self.camera, "unique_id", uid):
                verify_preview()
                self.assertIsNone(await self.begin())
        self.api.public_bootstrap.cameras["other"] = NS(id="other", mac=self.public.mac)
        verify_preview()
        self.assertIsNone(await self.begin())
        self.caller.assert_not_called()
        self.socket.socket.assert_not_called()

    async def test_talkback_lost_while_opening_session(self):
        async def change_speaker(_):
            self.public.feature_flags = NS(has_speaker=False)
            return TARGET
        self.caller.side_effect = change_speaker
        self.assertIsNone(await self.begin())
        self.assertFalse(self.bridge.owner)
        self.socket.socket.assert_not_called()

    async def test_prerequisite_errors_and_no_automatic_probes(self):
        def check_error(expected):
            self.conn.send_error.reset_mock()
            app.status(self.hass, self.conn, {"id": 8})
            self.conn.send_error.assert_called_once_with(8, expected, unittest.mock.ANY)
            self.conn.send_result.assert_not_called()

        with patch.object(self.hass.config_entries, "async_get_entry", return_value=None):
            check_error("protect_unavailable")
        with patch.object(self.hass.states, "get", return_value=NS(state="unavailable")):
            check_error("device_unavailable")
        with patch.object(self.camera, "disabled", True):
            check_error("invalid_pair")
        with patch.object(self.api, "create_talkback_session_public", None):
            app.status(self.hass, self.conn, {"id": 9})
            data = self.conn.send_result.call_args.args[1]
            self.assertEqual(data["camera"], "camera.entry")
            self.assertFalse(data["ready"])
            self.assertFalse(data["talkback_api"])
            self.assertIsNone(await self.begin())
            self.assertEqual(self.bridge.calls.snapshot()["state"], "idle")
            self.assertFalse(self.conn.subscriptions)
        self.caller.assert_not_called()
        self.socket.socket.assert_not_called()

    async def test_live_status_two_phones_and_tablet(self):
        phone, tablet = connection(), connection()
        clients = (self.conn, phone, tablet)
        for client in clients:
            app.subscribe(self.hass, client, {"id": 42})
            client.send_result.assert_called_once_with(42)
            self.assertEqual(client.send_event.call_args.args[1]["state"], "idle")
        self.press(self.ring_event())
        self.press(self.ring_event())
        self.caller.assert_not_called()
        token = await self.begin(source="phone")
        await app.start(self.hass, phone, {"id": 4, "camera": "camera.entry", "source": "phone"})
        phone.send_error.assert_called_once_with(4, "busy", unittest.mock.ANY)
        for n in range(2):
            app.send(self.hass, self.conn, {"id": 2+n, "session": token, "frames": [SILENCE]})
        app.stop(self.hass, self.conn, {"id": 5, "session": token})
        for client in clients:
            snapshots = [c.args[1] for c in client.send_event.call_args_list]
            self.assertEqual([s["state"] for s in snapshots],
                             ["idle", "ringing", "connecting", "active", "idle"])
            self.assertEqual(snapshots[-1], snapshots[0])
            self.assertEqual([s.get("name") for s in snapshots], [None, None, None, "Alex", None])
            self.assertTrue(all("history" not in s for s in snapshots))
            self.assertEqual(snapshots[-2]["source"], "phone")
            self.assertNotIn(token, repr(snapshots))
            self.assertNotIn("Example", repr(snapshots))
            self.assertNotIn("event-uuid", repr(snapshots))
        phone.subscriptions.pop(42)()
        tablet.user.permissions.check_entity.return_value = False
        await self.begin(source="tablet")
        self.assertEqual(phone.send_event.call_count, 5)
        self.assertEqual(tablet.send_event.call_count, 5)
        self.assertIsNone(self.conn.send_event.call_args.args[1].get("name"))
        app.send(self.hass, self.conn, {"id": 6, "session": self.bridge.token, "frames": [SILENCE]})
        self.assertEqual(self.conn.send_event.call_args.args[1]["name"], "Alex")
        self.assertEqual(self.conn.send_event.call_args.args[1]["source"], "tablet")
        self.assertEqual(phone.send_event.call_count, 5)
        self.assertEqual(tablet.send_event.call_count, 5)

    async def test_identity_follows_the_signed_in_account_on_any_device(self):
        for account, device in [("Alex Example", "phone"), ("Ada Example", "phone"),
                                ("Alex Example", "tablet"), ("Hall", "tablet")]:
            self.conn.user.name = account
            token = await self.begin(source=device)
            app.send(self.hass, self.conn, {"id": 2, "session": token, "frames": [SILENCE]})
            state = self.bridge.calls.snapshot()
            self.assertEqual(state["name"], account.split()[0])
            self.assertEqual(state["source"], device)
            app.stop(self.hass, self.conn, {"id": 3, "session": token})
            after = self.bridge.calls.snapshot()
            self.assertEqual(after["state"], "idle")
            self.assertNotIn("history", after)
            self.assertIsNone(after.get("name"))
            self.assertIsNone(after.get("answered_at"))

    async def test_only_new_rings_from_same_protect_doorbell(self):
        for key, value in (("device_id", "other"), ("config_entry_id", "other"),
                           ("platform", "other"), ("disabled", True)):
            with patch.object(self.ring, key, value):
                self.press(self.ring_event())
        self.press(self.ring_event(age=100))
        self.press(self.ring_event(kind="motion"))
        restored = self.ring_event()
        restored.data["old_state"] = None
        self.press(restored)
        same = self.ring_event()
        same.data["old_state"] = same.data["new_state"]
        self.press(same)
        self.assertEqual(self.bridge.calls.snapshot()["state"], "idle")
        self.press(self.ring_event())
        self.caller.side_effect = RuntimeError
        self.assertIsNone(await self.begin())
        self.assertEqual(self.bridge.calls.snapshot()["state"], "ringing")
        self.assertNotIn("history", self.bridge.calls.snapshot())

    async def test_no_privileged_data_or_stale_connection(self):
        denied = connection()
        denied.user.permissions.check_entity.return_value = False
        app.subscribe(self.hass, denied, {"id": 9})
        denied.send_error.assert_called_once_with(9, "unauthorized", unittest.mock.ANY)
        self.assertFalse(denied.subscriptions)
        self.conn.user.name = "example@example.org"
        token = await self.begin()
        app.send(self.hass, self.conn, {"id": 2, "session": token, "frames": [SILENCE]})
        self.assertIsNone(self.bridge.calls.snapshot()["name"])
        self.conn.subscriptions.popitem()[1]()
        observer = connection()
        app.subscribe(self.hass, observer, {"id": 1})
        self.assertEqual(observer.send_event.call_args.args[1]["state"], "idle")
        self.assertIsNone(observer.send_event.call_args.args[1].get("name"))
        await app.async_unload_entry(self.hass, self.entry)
        await app.async_setup_entry(self.hass, self.entry)
        self.assertEqual(observer.send_event.call_args.args[1]["state"], "idle")
        self.assertNotIn("history", observer.send_event.call_args.args[1])
        denied.send_event.assert_not_called()

    async def test_wrong_device_or_permissions(self):
        with patch.object(self.camera, "device_id", "other"):
            self.assertIsNone(await self.begin())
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
        self.conn.send_result.assert_called_once_with(2, {"ready": True, "camera": "camera.renamed",
            "capabilities": {"microphone": None, "speaker": True, "talkback": True, "ring": True},
            "version": app.VERSION, "talkback_api": True, "call": self.bridge.calls.snapshot()})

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
        self.assertTrue((Path(path) / "unifi-doorbell-live.js").is_file())
        self.assertEqual(app.ws.async_register_command.call_count, 7)
        old_url = self.bridge.card_url
        self.assertRegex(old_url, r"^/unifi_doorbell/unifi-doorbell-live\.js\?v=[0-9a-f]{16}$")
        app.frontend.add_extra_js_url.assert_called_with(self.hass, old_url)
        with patch.object(Path, "read_bytes", return_value=b"changed card"):
            await app.async_unload_entry(self.hass, self.entry)
            app.frontend.remove_extra_js_url.assert_called_with(self.hass, old_url)
            await app.async_setup_entry(self.hass, self.entry)
            new_url = self.hass.data[app.DOMAIN].card_url
            self.assertNotEqual(old_url, new_url)
            app.frontend.add_extra_js_url.assert_called_with(self.hass, new_url)
            await app.async_unload_entry(self.hass, self.entry)
            app.frontend.remove_extra_js_url.assert_called_with(self.hass, new_url)
        self.assertNotIn(app.DOMAIN, self.hass.data)
