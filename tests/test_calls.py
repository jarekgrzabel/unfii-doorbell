"""Exercise live call transitions with a manual clock, no HA instance or audio."""

import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock, patch


path = Path(__file__).resolve().parents[1] / "custom_components/unifi_doorbell/calls.py"
spec = importlib.util.spec_from_file_location("doorbell_calls", path)
calls = importlib.util.module_from_spec(spec)
spec.loader.exec_module(calls)
IDLE = dict(state="idle", name=None, source=None, ring_at=None, answered_at=None)


class CallTests(unittest.TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch.object(calls, "time", return_value=100))
        loop = self.enterContext(patch.object(calls, "get_running_loop")).return_value
        self.schedule = loop.call_later
        self.events = []
        self.call = calls.CallState(lambda: self.events.append(self.call.snapshot()))

    def test_phone_audio_and_disconnect(self):
        self.assertEqual(self.call.snapshot(), IDLE)
        self.call.ring("a")
        self.call.reserve("Alex", "phone")
        self.assertEqual(self.events[-1], dict(IDLE, state="connecting", ring_at=100))
        self.clock.return_value = 103
        self.call.answered()
        self.clock.return_value = 108
        self.call.answered()
        self.call.reserve("Other", "browser")
        self.call.ring("b")
        self.assertEqual(self.call.snapshot(), dict(
            state="active", name="Alex", source="phone", ring_at=100, answered_at=103
        ))
        self.call.close()
        self.call.close()
        self.call.answered()
        self.call.ring("b")
        self.schedule.call_args.args[1]()
        self.assertEqual([s["state"] for s in self.events],
                         ["ringing", "connecting", "active", "idle"])
        self.assertEqual(self.events[-1], IDLE)
        self.assertEqual(self.call.snapshot(), IDLE)

    def test_repeat_press_renews_timeout_and_duplicate_is_ignored(self):
        self.call.ring("a")
        self.call.ring("a")
        self.assertEqual(self.schedule.call_args.args[0], 45)
        self.clock.return_value = 106
        self.call.ring("b")
        self.call.ring("a")
        self.assertEqual(self.schedule.call_count, 2)
        self.assertEqual(self.events[-1], dict(IDLE, state="ringing", ring_at=106))
        self.schedule.call_args.args[1]()
        self.call.ring("b")
        self.assertEqual([s["state"] for s in self.events], ["ringing", "ringing", "idle"])
        self.assertEqual(self.call.snapshot(), IDLE)

    def test_failed_connection_then_shared_tablet(self):
        timer = self.schedule.return_value
        self.call.ring("a")
        self.call.reserve("Alex", "browser")
        self.call.close()
        timer.cancel.assert_not_called()
        self.assertEqual(self.events[-1], self.events[0])
        self.assertNotIn("Alex", str(self.events))
        self.call.reserve("Hall", "tablet")
        self.call.answered()
        timer.cancel.assert_called_once()
        self.assertEqual(self.events[-1]["source"], "tablet")
        self.assertEqual(self.events[-1]["name"], "Hall")
        self.call.close()
        self.assertEqual(self.events[-1], IDLE)

    def test_timeout_during_setup(self):
        self.call.ring("a")
        self.call.reserve("Alex", "phone")
        self.schedule.call_args.args[1]()
        self.assertEqual(self.call.snapshot(), dict(IDLE, state="connecting"))
        self.call.close()
        self.assertEqual(self.events[-1], IDLE)
        self.call.reserve("Alex", "phone")
        self.call.ring("b")
        self.schedule.call_args.args[1]()
        self.call.answered()
        self.assertEqual(self.call.snapshot()["state"], "active")
        self.call.close()
        self.assertEqual(self.events[-1], IDLE)

    def test_outgoing_attempts(self):
        self.call.reserve("Alex", "browser")
        self.call.close()
        self.assertEqual(self.call.snapshot(), IDLE)
        self.call.reserve("Other", "phone")
        self.call.answered()
        self.assertEqual(self.call.snapshot(), dict(
            IDLE, state="active", name="Other", source="phone", answered_at=100
        ))
        self.call.close()
        self.assertEqual(self.call.snapshot(), IDLE)

    def test_renewal_and_unload_cancel_timers(self):
        old, new = Mock(), Mock()
        self.schedule.side_effect = [old, new]
        self.call.ring("a")
        self.call.ring("b")
        old.cancel.assert_called_once()
        self.call.reserve("Alex", "phone")
        self.call.shutdown()
        self.call.shutdown()
        new.cancel.assert_called_once()
        self.schedule.call_args.args[1]()
        self.call.answered()
        self.assertEqual(self.call.snapshot(), IDLE)
