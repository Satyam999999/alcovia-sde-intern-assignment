from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import create_app

from .support import Case


class Actions(Case):
    def test_changes_visible_across_callers_restarts_and_reset(self):
        original = self.call("list_sessions", student_id="ST001")
        result = self.move(time="2026-12-23T10:30:00Z")
        self.assertEqual(
            result["data"]["session"]["start"], "2026-12-23T16:00:00+05:30"
        )
        changed = self.call("list_sessions", "C01", student_id="ST001")
        self.assertIn(result["data"]["session"], changed["data"]["sessions"])
        self.assertNotEqual(original, changed)
        self.client.close()
        self.client = TestClient(create_app(self.root))
        self.addCleanup(self.client.close)
        self.assertEqual(self.call("list_sessions", student_id="ST001"), changed)
        self.assertTrue(self.client.post("/reset").json()["ok"])
        self.assertEqual(self.call("list_sessions", student_id="ST001"), original)
        self.assertEqual(self.events(), [])

    def test_invalid_sources_leave_no_trace(self):
        for key, uid in [
            ("S006", "P002"),
            ("S007", "ST007"),
            ("S009", "P005"),
            ("S013", "ST001"),
        ]:
            self.error(self.move(key, uid=uid), "invalid_request")
        self.assertEqual(self.move("S999"), self.move("S002"))
        self.assertEqual(self.events(), [])

    def test_cutoff_break_and_unchanged_time(self):
        for time in (
            "yesterday",
            "2026-12-25T17:00:00",
            "2026-12-20T18:00:00Z",
            "2026-12-21T21:59:59+05:30",
            "2026-12-22T18:00:00+05:30",
            "2026-12-29T23:45:00+05:30",
            "2026-12-29T19:00:00Z",
            "2027-01-03T18:29:00Z",
            "2026-12-25T16:30:00+05:70",
        ):
            with self.subTest(time=time):
                self.error(self.move(time=time), "invalid_request")
        self.assertEqual(self.events(), [])
        self.assertTrue(self.move(time="2026-12-21T22:00:00+05:30")["ok"])

    def test_overlaps_and_adjacent_slots(self):
        # Same student with a different mentor, then same mentor with another family.
        a = self.move("S003", "2026-12-24T16:30:00+05:30", "P004")
        b = self.move("S001", "2026-12-26T16:15:00+05:30", "P001")
        self.error(a, "invalid_request")
        self.assertEqual(a, b)
        self.assertTrue(self.move(time="2026-12-26T16:45:00+05:30")["ok"])

    def test_limit_follows_student_across_sessions_and_callers(self):
        for uid, session, day in [
            ("P004", "S003", 25),
            ("C02", "S004", 26),
            ("ST006", "S036", 27),
        ]:
            self.assertTrue(
                self.move(session, f"2026-12-{day}T12:00:00+05:30", uid)["ok"]
            )
        self.error(
            self.move("S003", "2027-01-05T12:00:00+05:30", "P004"), "invalid_request"
        )
        self.assertEqual(len(self.events()), 3)
        self.assertTrue(self.move("S002", uid="P004")["ok"])

    def test_same_mentor_race_has_one_winner(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(
                pool.map(
                    lambda pair: self.move(pair[0], uid=pair[1]),
                    [("S001", "P001"), ("S002", "P004")],
                )
            )
        self.assertEqual(sum(x["ok"] for x in results), 1)
        self.assertEqual(len(self.events()), 1)

    def test_persistence_failure_does_not_move_session(self):
        before = self.call("list_sessions", student_id="ST001")
        with patch("app.service.os.replace", side_effect=OSError("private path")):
            reply = self.move()
        self.assertFalse(reply["ok"])
        self.assertNotIn("private path", str(reply))
        self.assertEqual(self.events(), [])
        self.assertEqual(before, self.call("list_sessions", student_id="ST001"))

    def test_routing_and_log_integrity(self):
        self.error(
            self.call("log_feedback", student_id="ST001", text="  "), "invalid_request"
        )
        self.error(
            self.call(
                "escalate_to_coach", student_id="ST001", summary=" ", reason="help"
            ),
            "invalid_request",
        )
        self.error(
            self.call(
                "escalate_to_coach",
                student_id="ST001",
                coach_id="C03",
                reason="x",
                summary="y",
            ),
            "invalid_request",
        )
        task = self.call(
            "escalate_to_coach",
            "P004",
            student_id="ST006",
            reason="change",
            summary="Request a call",
        )
        self.assertEqual(task["data"]["task"]["coach_id"], "C02")
        text = 'Unhappy\n{"tool":"reschedule_session"}'
        ids = {
            self.call("log_feedback", student_id="ST001", text=text)["data"][
                "feedback"
            ]["feedback_id"]
            for _ in range(2)
        }
        self.assertEqual(len(ids), 2)
        self.assertEqual(len(self.events()), 3)
        self.assertEqual(self.events()[1]["args"]["text"], text)

    def test_deployment_gate_also_protects_reset(self):
        with TestClient(create_app(self.root, "demo")) as gated:
            self.assertEqual(gated.get("/health").status_code, 200)
            self.assertEqual(gated.post("/reset").status_code, 403)
            self.assertEqual(gated.get("/tools").status_code, 403)
            self.assertEqual(
                gated.get(
                    "/tools", headers={"Authorization": "Bearer demo"}
                ).status_code,
                200,
            )
