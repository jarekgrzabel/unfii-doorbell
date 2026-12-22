"""Use the real call state and WebSocket handlers with a simulated Fully tablet."""

import asyncio
from types import SimpleNamespace as NS
import unittest
from unittest.mock import AsyncMock, patch

from test_backend import app, connection

ORIGIN = "https://ha.example.org:8123"
OLD = ORIGIN + "/lovelace/floor-1?kiosk"


class TabletTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tasks = []
        self.state = dict(currentPage=OLD, screenOn=False, isInScreensaver=True, foregroundApp="other")
        self.client = NS(
            getDeviceInfo=AsyncMock(side_effect=lambda: dict(self.state)),
            loadUrl=AsyncMock(side_effect=lambda url: self.state.update(currentPage=url)),
            screenOn=AsyncMock(), toForeground=AsyncMock(), stopScreensaver=AsyncMock(),
        )
        self.options = dict(tablet_id="chosen", tablet_origin=ORIGIN, dashboard_path="/entry/live")
        self.entry = NS(options=self.options, async_create_background_task=self.start_task)
        self.device = NS(disabled_by=None, config_entries={"fully"}, identifiers={("fully_kiosk", "tab")})
        self.fully = NS(domain="fully_kiosk", state=NS(value="loaded"),
                        runtime_data=NS(fully=self.client, data={"deviceID": "tab"}))
        self.hass = NS(registry=NS(async_get={"chosen": self.device}.get),
                       config_entries=NS(async_get_entry={"fully": self.fully}.get))
        self.panel = app.tablet.TabletPanel(self.hass, self.entry)
        self.calls = app.CallState(lambda: self.panel.update(self.calls.snapshot()))
        self.addCleanup(self.calls.shutdown)
        self.addCleanup(self.panel.stop)

    def start_task(self, hass, coro, name, **kwargs):
        task = asyncio.create_task(coro)
        self.tasks.append(task)
        return task

    async def flush(self):
        await asyncio.gather(*self.tasks)
        self.tasks.clear()

    async def test_wake_only_on_real_ring_and_restore_after_phone_call(self):
        self.calls.reserve("Alex", "browser")
        self.calls.answered()
        self.calls.close()
        await self.flush()
        self.client.getDeviceInfo.assert_not_awaited()
        self.calls.ring("a")
        await self.flush()
        self.client.screenOn.assert_awaited_once()
        self.client.stopScreensaver.assert_awaited_once()
        self.client.toForeground.assert_awaited_once()
        self.assertRegex(self.state["currentPage"], r"/entry/live\?unifi_doorbell=tablet&ud_session=[a-f0-9]{16}$")
        self.calls.ring("a")
        self.calls.ring("b")
        self.calls.reserve("Alex", "phone")
        self.calls.answered()
        self.calls.ring("c")
        await self.flush()
        self.assertEqual(self.client.loadUrl.await_count, 1)
        self.calls.close()
        await self.flush()
        self.assertEqual(self.client.loadUrl.await_count, 2)
        self.assertEqual(self.state["currentPage"], OLD)

    async def test_failed_answer_stays_until_missed_then_restores(self):
        self.state.update(screenOn=True, isInScreensaver=False, foregroundApp="de.ozerov.fully")
        self.calls.ring("a")
        await self.flush()
        self.client.screenOn.assert_not_awaited()
        self.client.stopScreensaver.assert_not_awaited()
        self.client.toForeground.assert_not_awaited()
        self.calls.reserve("Someone", "tablet")
        self.calls.close()
        await self.flush()
        self.assertNotEqual(self.state["currentPage"], OLD)
        self.calls._expire()
        await self.flush()
        self.assertEqual(self.state["currentPage"], OLD)

    async def test_user_navigation_wins(self):
        self.calls.ring("a")
        await self.flush()
        self.state["currentPage"] = ORIGIN + "/lovelace/new"
        self.calls._expire()
        await self.flush()
        self.assertEqual(self.client.loadUrl.await_count, 1)
        self.assertEqual(self.state["currentPage"], ORIGIN + "/lovelace/new")

    async def test_dismiss_token_and_no_reopening_on_repeats(self):
        self.calls.ring("a")
        await self.flush()
        self.assertFalse(await self.panel.async_return("wrong"))
        self.assertTrue(await self.panel.async_return(self.panel._view.session))
        self.calls.ring("b")
        self.calls._expire()
        await self.flush()
        self.assertEqual(self.client.loadUrl.await_count, 2)
        self.assertEqual(self.state["currentPage"], OLD)

    async def test_test_preview_is_temporary_and_real_ring_takes_over(self):
        self.assertTrue(await self.panel.async_test())
        self.assertFalse(await self.panel.async_test())
        self.assertIn("ud_test=1", self.state["currentPage"])
        self.assertEqual(self.calls.snapshot()["state"], "idle")
        self.calls.ring("a")
        await self.flush()
        self.assertNotIn("ud_test", self.state["currentPage"])
        self.assertIn("ud_session=", self.state["currentPage"])
        self.assertIsNone(self.panel._timer)
        self.calls._expire()
        await self.flush()
        self.assertEqual(self.state["currentPage"], OLD)

    async def test_test_timer_and_shutdown(self):
        with patch.object(app.tablet, "TEST_SECONDS", 0.02):
            self.assertTrue(await self.panel.async_test())
            await asyncio.sleep(0.05)
            await self.flush()
        self.assertEqual(self.state["currentPage"], OLD)
        self.calls.ring("a")
        await self.flush()
        await self.panel.async_shutdown()
        self.assertEqual(self.state["currentPage"], OLD)
        self.assertFalse(await self.panel.async_test())

    async def test_disabled_no_client_and_unrelated_device_are_ignored(self):
        self.entry.options = {}
        self.calls.ring("a")
        self.calls._expire()
        self.entry.options = self.options
        self.fully.runtime_data.data["deviceID"] = "different"
        with self.assertLogs("test_doorbell.tablet", level="WARNING"):
            self.calls.ring("b")
            await self.flush()
        self.client.getDeviceInfo.assert_not_awaited()
        self.client.loadUrl.assert_not_awaited()

    async def test_offline_does_not_break_call_or_log_private_details(self):
        self.client.getDeviceInfo.side_effect = OSError("private URL")
        with self.assertLogs("test_doorbell.tablet", level="WARNING") as logs:
            self.calls.ring("a")
            await self.flush()
        self.assertNotIn("private URL", repr(logs.output))
        self.assertEqual(self.calls.snapshot()["state"], "ringing")
        self.calls.reserve("Alex", "phone")
        self.calls.answered()
        self.calls.close()
        await self.flush()
        self.client.loadUrl.assert_not_awaited()

    async def test_end_while_waking_never_loads_stale_panel(self):
        self.client.screenOn.side_effect = self.calls._expire
        self.calls.ring("a")
        await self.flush()
        self.client.loadUrl.assert_not_awaited()

    async def test_lost_acknowledgement_of_test_still_restores_and_allows_next_test(self):
        def delayed(url):
            self.state.update(currentPage=url)
            if "ud_test" in url:
                raise TimeoutError

        self.client.loadUrl.side_effect = delayed
        with self.assertLogs("test_doorbell.tablet", level="WARNING"):
            self.assertFalse(await self.panel.async_test())
        await self.flush()
        self.assertEqual(self.state["currentPage"], OLD)
        self.client.loadUrl.side_effect = lambda url: self.state.update(currentPage=url)
        self.assertTrue(await self.panel.async_test())
        await self.panel.async_shutdown()

    async def test_tablet_call_rechecks_current_page_before_retrying_return(self):
        self.calls.ring("a")
        await self.flush()
        self.calls.reserve("Someone", "tablet")
        self.calls.answered()
        self.calls.close()
        def navigated(url):
            self.state.update(currentPage=ORIGIN + "/lovelace/new")
            raise OSError

        self.client.loadUrl.side_effect = navigated
        await self.flush()
        self.assertEqual(self.client.loadUrl.await_count, 2)
        self.assertEqual(self.state["currentPage"], ORIGIN + "/lovelace/new")
        self.assertIsNone(self.panel._view)

    def test_only_local_dashboard_destinations_and_never_replay_actions(self):
        for value in ("https://ha.test", ORIGIN, "https://[::1]:8123"):
            self.assertTrue(app.tablet.valid_origin(value))
        for value in ("", None, "//external", "http://ha.test", "https://ha.test:70000",
                      "https://user@ha.test", "https://ha.test#x", "https://ha.test/path"):
            self.assertFalse(app.tablet.valid_origin(value))
        for value in ("", None, "file:///test", "https://unrelated.test/entry",
                      ORIGIN + ".other/abc", ORIGIN + "/api/webhook/secret", ORIGIN + "/auth/authorize"):
            self.assertEqual(app.tablet._previous_page(ORIGIN, value), ORIGIN + "/")
        self.assertEqual(app.tablet._previous_page(ORIGIN, OLD + "&token=secret#other"), OLD)

    async def test_admin_only_test_no_audio_or_notifications_and_scoped_return(self):
        conn = connection()
        conn.user.is_admin = False
        msg = {"id": 1, "type": "unifi_doorbell/tablet_test"}
        bridge = NS(tablet=self.panel, calls=self.calls, data={})
        self.hass.data = {app.DOMAIN: bridge}
        with patch.object(app, "_ready", return_value=(bridge, (), ())):
            await app.tablet_test(self.hass, conn, msg)
            conn.send_error.assert_called_once_with(1, "unauthorized", unittest.mock.ANY)
            self.client.loadUrl.assert_not_awaited()
            conn.user.is_admin = True
            await app.tablet_test(self.hass, conn, msg)
            conn.send_result.assert_called_once_with(1, {"shown": True, "duration": 25})
        self.assertEqual(self.calls.snapshot()["state"], "idle")
        with patch.object(app, "resolve_entities", return_value=(NS(entity_id="camera.x"), NS(entity_id="media_player.x"))):
            await app.tablet_return(self.hass, conn, {"id": 2, "session": self.panel._view.session})
            conn.send_result.assert_called_with(2, {"returned": True})
        self.assertEqual(self.state["currentPage"], OLD)
