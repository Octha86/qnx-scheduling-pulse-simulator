import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from qnx_sim import Simulator  # noqa: E402

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def run(name, **overrides):
    scenario = json.loads((EXAMPLES / f"{name}.json").read_text())
    scenario.update(overrides)
    return Simulator(scenario).run()


class TestScheduling(unittest.TestCase):
    def test_higher_priority_preempts(self):
        r = Simulator({"duration": 10, "threads": [
            {"name": "low", "priority": 10, "program": [{"op": "cpu", "ticks": 6}]},
            {"name": "high", "priority": 30, "arrival": 2,
             "program": [{"op": "cpu", "ticks": 2}]},
        ]}).run()
        self.assertEqual([t["running"] for t in r["trace"][:5]],
                         ["low", "low", "high", "high", "low"])

    def test_rr_rotates_every_4_ticks_fifo_does_not(self):
        r = run("fifo-vs-rr")
        rr = [t["running"] for t in r["trace"][:8]]
        self.assertEqual(rr, ["rr_a"] * 4 + ["rr_b"] * 4)
        fifo_done = r["threads"]["fifo_a"]["completions"][0]["finish"]
        self.assertLess(fifo_done,
                        r["threads"]["fifo_b"]["completions"][0]["finish"])

    def test_priority_inheritance_bounds_inversion(self):
        on = run("priority-inversion")
        off = run("priority-inversion", mutex_priority_inheritance=False)
        self.assertEqual(on["priority_inversion_ticks"], 0)
        self.assertGreater(off["priority_inversion_ticks"], 0)
        self.assertEqual(on["threads"]["high_control"]["deadline_misses"], 0)
        self.assertEqual(off["threads"]["high_control"]["deadline_misses"], 1)

    def test_sporadic_budget_protects_control(self):
        r = run("sporadic-budget")
        self.assertEqual(r["threads"]["control"]["deadline_misses"], 0)
        self.assertEqual(len(r["threads"]["control"]["completions"]), 4)
        kinds = [e["kind"] for e in r["events"]]
        self.assertIn("budget_exhausted", kinds)
        self.assertIn("replenish", kinds)

    def test_pulse_wakes_receiver_at_pulse_priority(self):
        r = run("pulse-timer")
        # controller (base prio 15) preempts ui (20) once pulse (35) lands
        self.assertEqual(r["trace"][5]["running"], "controller")
        pulses = [e for e in r["events"] if e["kind"] == "pulse"]
        self.assertEqual(len(pulses), 2)

    def test_message_server_inherits_client_priority(self):
        r = run("message-inheritance")
        # server (10) runs ahead of mid_noise (20) while serving client (30)
        self.assertEqual([t["running"] for t in r["trace"][2:8]],
                         ["server"] * 6)
        self.assertEqual(r["threads"]["client_high"]["deadline_misses"], 0)

    def test_invalid_priority_and_policy_rejected(self):
        with self.assertRaises(ValueError):
            Simulator({"threads": [{"name": "x", "priority": 999}]})
        with self.assertRaises(ValueError):
            Simulator({"threads": [{"name": "x", "priority": 10,
                                    "policy": "CFS"}]})

    def test_deterministic(self):
        self.assertEqual(run("priority-inversion"), run("priority-inversion"))


if __name__ == "__main__":
    unittest.main()
