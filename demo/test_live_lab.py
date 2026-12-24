"""End-to-end tests using actual isolated toy-service HTTP calls."""

import unittest

from langgraph.types import Command

from .engine import make_graph
from .live_lab import capture


class LiveLabTests(unittest.TestCase):
    def test_injected_faults_and_real_dependency_effects(self):
        scenarios = [
            ("user-outage", [500, 502, 202], "user-dependency"),
            ("checkout-outage", [200, 500, 202], "checkout-service"),
            ("notification-outage", [200, 201, 500], "notification-service"),
            ("healthy", [200, 201, 202], None),
        ]
        for scenario, statuses, expected in scenarios:
            with self.subTest(scenario=scenario):
                observations = capture(scenario)
                self.assertEqual([row["status"] for row in observations], statuses)
                graph = make_graph()
                config = {"configurable": {"thread_id": scenario}}
                state = graph.invoke(
                    {
                        "scenario": scenario,
                        "source": "local_http_probe",
                        "observations": observations,
                    },
                    config,
                )
                if expected:
                    self.assertEqual(state["hypotheses"][0]["id"], expected)
                    self.assertIn("__interrupt__", state)
                    state = graph.invoke(
                        Command(
                            resume={
                                "decision": "confirmed",
                                "hypothesis_id": expected,
                                "note": "Test reviewer",
                            }
                        ),
                        config,
                    )
                    self.assertEqual(state["report"]["status"], "confirmed")
                else:
                    self.assertFalse(state["hypotheses"])
                    self.assertEqual(state["report"]["status"], "no_hypothesis")
                self.assertEqual(state["report"]["source"], "local_http_probe")


if __name__ == "__main__":
    unittest.main()
