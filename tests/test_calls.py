"""Exercise call transitions with a manual clock, no HA instance or audio."""

import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock, patch


path = Path(__file__).resolve().parents[1] / "custom_components/unifi_doorbell/calls.py"
spec = importlib.util.spec_from_file_location("doorbell_calls", path)
calls = importlib.util.module_from_spec(spec)
spec.loader.exec_module(calls)


class CallTests(unittest.TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch.object(calls, "time", return_value=100))
        loop = self.enterContext(patch.object(calls, "get_running_loop")).return_value
        self.schedule = loop.call_later
        self.events = []
        self.log = calls.CallLog(lambda: self.events.append(self.log.snapshot()))

    def test_phone_audio_and_disconnect(self):
        self.assertEqual(self.log.snapshot()["state"], "idle")
        self.log.ring("a")
        self.log.reserve("Alex", "phone")
        self.assertIsNone(self.events[-1]["answered_at"])
        self.clock.return_value = 103
        self.log.answered()
        self.clock.return_value = 108
        self.log.answered()
        self.log.reserve("Other", "browser")
        self.log.ring("b")
        self.log.close()
        self.log.close()
        self.log.answered()
        self.log.ring("b")
        self.assertEqual([s["state"] for s in self.events],
                         ["ringing", "connecting", "active", "ended"])
        row = dict(state="ended", name="Alex", source="phone",
                   ring_at=100, answered_at=103, ended_at=108)
        self.assertEqual(self.log.snapshot(), {**row, "history": [row]})
        self.assertEqual(self.events[2]["history"], [])

    def test_two_presses_one_missed_call(self):
        self.log.ring("a")
        self.log.ring("a")
        self.assertEqual(self.schedule.call_args.args[0], 45)
        self.clock.return_value = 106
        self.log.ring("b")
        self.log.ring("a")
        self.assertEqual(self.schedule.call_count, 2)
        self.clock.return_value = 151
        self.schedule.call_args.args[1]()
        self.assertEqual([s["state"] for s in self.events],
                         ["ringing", "ringing", "missed"])
        self.assertEqual(self.log.snapshot()["history"], [
            dict(state="missed", name=None, source=None,
                 ring_at=106, answered_at=None, ended_at=151)
        ])

    def test_failed_connection_then_shared_tablet(self):
        timer = self.schedule.return_value
        self.log.ring("a")
        self.log.reserve("Alex", "browser")
        self.log.close()
        timer.cancel.assert_not_called()
        self.assertEqual(self.events[-1], self.events[0])
        self.log.reserve("Hall", "tablet")
        self.log.answered()
        timer.cancel.assert_called_once()
        self.log.close()
        self.assertEqual(self.events[-1]["source"], "tablet")
        self.assertEqual(self.events[-1]["history"][0]["name"], "Hall")
        self.assertEqual(len(self.events[-1]["history"]), 1)

    def test_timeout_during_setup(self):
        self.log.ring("a")
        self.log.reserve("Alex", "phone")
        self.schedule.call_args.args[1]()
        self.assertEqual(self.log.snapshot()["state"], "connecting")
        self.log.close()
        self.assertEqual(self.events[-1]["state"], "missed")
        self.assertIsNone(self.events[-1]["name"])
        self.log.reserve("Alex", "phone")
        self.log.ring("b")
        self.schedule.call_args.args[1]()
        self.log.answered()
        self.log.close()
        self.assertEqual([s["state"] for s in self.events[-1]["history"]],
                         ["ended", "missed"])

    def test_outgoing_no_false_misses_and_bounded_history(self):
        self.log.reserve("Alex", "browser")
        self.log.close()
        self.assertEqual(self.log.snapshot()["state"], "idle")
        for i in range(12):
            self.clock.return_value = 100 + i
            self.log.reserve("Alex", "phone")
            self.log.answered()
            self.log.close()
        last = self.log.snapshot()
        self.log.reserve("Other", "browser")
        self.log.close()
        self.assertEqual(self.log.snapshot(), last)
        self.assertEqual([s["answered_at"] for s in last["history"]],
                         list(range(111, 101, -1)))
        self.assertIsNone(last["ring_at"])
        last["history"][0]["name"] = "Changed"
        self.assertEqual(self.log.snapshot()["history"][0]["name"], "Alex")

    def test_renewal_and_unload_cancel_timers(self):
        old, new = Mock(), Mock()
        self.schedule.side_effect = [old, new]
        self.log.ring("a")
        self.log.ring("b")
        old.cancel.assert_called_once()
        self.log.shutdown()
        self.log.shutdown()
        new.cancel.assert_called_once()
