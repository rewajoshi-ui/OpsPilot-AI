"""Run: python -m unittest demo.test_demo -v (no DB, no network)."""

import unittest

import httpx

from .app import app


class InvestigationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        )

    async def asyncTearDown(self):
        await self.client.aclose()

    async def investigate(self, scenario):
        response = await self.client.post("/api/investigate", json={"scenario": scenario})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    async def test_home_and_scenarios(self):
        self.assertIn("Incident Lab", (await self.client.get("/")).text)
        self.assertEqual(len((await self.client.get("/api/scenarios")).json()["fixtures"]), 5)

    async def test_upstream_failure_and_human_confirm(self):
        state = await self.investigate("user-outage")
        self.assertEqual(state["status"], "review")
        self.assertNotIn("report", state)
        self.assertEqual(state["hypotheses"][0]["id"], "user-dependency")
        self.assertEqual(state["hypotheses"][0]["evidence_ids"], ["E1", "E2"])
        response = await self.client.post(
            "/api/review",
            json={
                "run_id": state["run_id"],
                "hypothesis_id": "user-dependency",
                "decision": "confirmed",
                "note": "Evidence E1 and E2 reviewed.",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(result["report"]["status"], "confirmed")
        self.assertEqual(result["report"]["review_note"], "Evidence E1 and E2 reviewed.")
        repeated = await self.client.post(
            "/api/review",
            json={
                "run_id": state["run_id"],
                "hypothesis_id": "user-dependency",
                "decision": "rejected",
            },
        )
        self.assertEqual(repeated.status_code, 409)

    async def test_reject_unresolved_and_invalid_candidate(self):
        state = await self.investigate("checkout-outage")
        self.assertEqual(state["hypotheses"][0]["id"], "checkout-service")
        review = {"run_id": state["run_id"], "hypothesis_id": "not-real", "decision": "rejected"}
        self.assertEqual((await self.client.post("/api/review", json=review)).status_code, 422)
        review["hypothesis_id"] = "checkout-service"
        result = (await self.client.post("/api/review", json=review)).json()
        self.assertEqual(result["report"]["status"], "rejected")
        self.assertIn("unresolved", result["report"]["summary"])

    async def test_notification_best_effort(self):
        state = await self.investigate("notification-outage")
        self.assertEqual([h["id"] for h in state["hypotheses"]], ["notification-service"])
        self.assertIn("checkout succeeded", state["hypotheses"][0]["explanation"])

    async def test_healthy_does_not_claim_systemwide_health(self):
        state = await self.investigate("healthy")
        self.assertEqual(state["hypotheses"], [])
        self.assertEqual(state["report"]["status"], "no_hypothesis")
        self.assertIn("not proof", state["report"]["summary"])

    async def test_uncertainty_and_input_boundaries(self):
        state = await self.investigate("uncertain")
        self.assertEqual(state["hypotheses"][0]["id"], "checkout-uncertain")
        self.assertEqual(state["hypotheses"][0]["score"], 45)
        response = await self.client.post(
            "/api/investigate", json={"scenario": "http://outside.example"}
        )
        self.assertEqual(response.status_code, 400)

    async def test_parallel_independent_review_state(self):
        first = await self.investigate("user-outage")
        second = await self.investigate("checkout-outage")
        self.assertNotEqual(first["run_id"], second["run_id"])
        response = await self.client.post(
            "/api/review",
            json={
                "run_id": second["run_id"],
                "hypothesis_id": "user-dependency",
                "decision": "confirmed",
            },
        )
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
