from app.data import load

from .support import Case


class Reads(Case):
    def test_actual_time_beats_stale_status(self):
        def ids(sid, status):
            return [
                s["session_id"]
                for s in self.call("list_sessions", sid, student_id=sid, status=status)[
                    "data"
                ]["sessions"]
            ]

        self.assertIn("S006", ids("ST002", "past"))
        self.assertNotIn("S006", ids("ST002", "upcoming"))
        self.assertEqual(ids("ST007", "upcoming")[0], "S007")
        self.assertNotIn("S009", ids("ST004", "upcoming"))
        self.assertEqual(ids("ST012", "past").count("S057"), 1)
        self.assertEqual(ids("ST013", "upcoming"), [])

    def test_mixed_dates_and_case(self):
        for sid, day, key in [
            ("ST002", "2026-12-17", "L006"),
            ("ST003", "2026-11-02", "L010"),
            ("ST006", "2026-12-07", "L023"),
            ("ST011", "2026-11-09", "L042"),
        ]:
            result = self.call(
                "get_progress", sid, student_id=sid, **{"from": day, "to": day}
            )
            (entry,) = result["data"]["entries"]
            self.assertEqual(
                (entry["log_id"], entry["date"], entry["student_id"]), (key, day, sid)
            )
            self.assertNotIn("logged_by", entry)

    def test_dates_must_be_real_and_ordered(self):
        for bounds in [
            {"from": "2026-02-29"},
            {"to": "yesterday"},
            {"from": "2026-12-12", "to": "2026-11-01"},
        ]:
            self.error(
                self.call("get_progress", student_id="ST001", **bounds),
                "invalid_request",
            )

    def test_absence_and_contradiction_are_distinct(self):
        self.error(self.call("get_roadmap", "P015", student_id="ST015"), "not_found")
        self.assertEqual(
            self.call("get_progress", "ST015", student_id="ST015")["data"]["entries"],
            [],
        )
        self.error(
            self.call("get_roadmap", "C01", student_id="ST002"), "needs_clarification"
        )
        self.error(self.call("get_roadmap", "C02", student_id="ST002"), "forbidden")

    def faq(self, q, uid="ST001"):
        return [
            x["faq_id"]
            for x in self.call("search_faqs", uid, query=q)["data"]["results"]
        ]

    def test_every_published_question_and_role(self):
        for faq in load("faqs"):
            key = faq["faq_id"]
            newest = {"F002": "F017", "F003": "F018"}.get(key, key)
            for uid in ("ST001", "P004", "C02"):
                with self.subTest(key=key, uid=uid):
                    ids = self.faq(faq["question"], uid)
                    if faq["audience"] == "internal" and uid != "C02":
                        self.assertEqual(ids, [])
                    else:
                        self.assertEqual(ids, [newest])

    def test_policy_paraphrases_and_abstention(self):
        for q, key in [
            ("refund window", "F018"),
            ("how much notice to move a session", "F017"),
            ("winter holidays", "F016"),
            ("switch my mentor", "F010"),
            ("session length", "F004"),
            ("WhatsApp support timings", "F022"),
            ("sibling discount", "F015"),
        ]:
            self.assertEqual(self.faq(q)[0], key)
        for q in (
            "stock prices",
            "retention discount",
            "escalation SLA",
            "mentor salary",
            "session",
        ):
            self.assertEqual(self.faq(q), [])

    def test_mentor_change_is_not_a_duration_question(self):
        self.assertEqual(self.faq("How long does a mentor change take?"), ["F010"])
        self.assertEqual(self.faq("I missed a session"), ["F005"])
        self.assertEqual(self.faq("missed my flight"), [])

    def test_catalog_policy_still_agrees_with_scheduling_rules(self):
        answer = self.call("search_faqs", query="reschedule")["data"]["results"][0][
            "answer"
        ]
        self.assertIn("12 hours", answer)
        self.assertIn("3 sessions a month", answer)
        closure = self.call("search_faqs", query="winter break")["data"]["results"][0][
            "answer"
        ]
        self.assertIn("30 December to 3 January", closure)
