from app.data import load

from .support import Case


class Access(Case):
    def test_contract_examples(self):
        for sample in load("sample_calls"):
            name = sample["tool"]
            with self.subTest(tool=name):
                result = self.client.post(
                    "/tools/" + name, json=sample["request"]
                ).json()
                expected = sample["response"]
                for kind in ("task", "feedback"):
                    if kind in expected["data"]:
                        key = kind + "_id"
                        self.assertTrue(result["data"][kind][key])
                        expected["data"][kind][key] = result["data"][kind][key]
                self.assertEqual(result, expected)
        self.assertEqual(len(self.events()), 3)

    def test_catalog_matches_calls(self):
        tools = self.client.get("/tools").json()
        self.assertEqual(len(tools), 8)
        schemas = {t["name"]: t["parameters"] for t in tools}
        for example in load("sample_calls"):
            schema = schemas[example["tool"]]
            self.assertFalse(schema["additionalProperties"])
            self.assertTrue(
                set(example["request"]["args"]) <= set(schema["properties"])
            )
            self.assertTrue(
                set(schema.get("required", [])) <= set(example["request"]["args"])
            )

    def test_every_caller_against_every_student(self):
        # Independent oracle from the student side of the relationship.
        students = load("students")
        for uid in (
            [s["student_id"] for s in students]
            + [p["parent_id"] for p in load("parents")]
            + [c["coach_id"] for c in load("coaches")]
        ):
            allowed = {
                s["student_id"]
                for s in students
                if uid in [s["student_id"], s["coach_id"], *s["parent_ids"]]
            }
            visible = self.call("list_students", uid)["data"]["students"]
            self.assertEqual({x["student_id"] for x in visible}, allowed)
            for item in visible:
                self.assertEqual(
                    set(item), {"student_id", "name", "grade", "status", "coach_id"}
                )
            for s in students:
                sid = s["student_id"]
                with self.subTest(uid=uid, sid=sid):
                    result = self.call("list_sessions", uid, student_id=sid)
                    if sid not in allowed:
                        self.error(result, "forbidden")
                    else:
                        for row in result["data"]["sessions"]:
                            self.assertEqual(row["student_id"], sid)
                            self.assertEqual(
                                set(row),
                                {
                                    "session_id",
                                    "student_id",
                                    "mentor_name",
                                    "type",
                                    "start",
                                    "duration_min",
                                    "status",
                                    "summary",
                                },
                            )

    def test_outside_scope_across_tools(self):
        for uid in ("P001", "C03", "ST005"):
            for tool, more in [
                ("get_progress", {}),
                ("get_roadmap", {}),
                ("log_feedback", {"text": "abc"}),
                ("escalate_to_coach", {"reason": "who", "summary": "oops"}),
            ]:
                self.error(
                    self.call(tool, uid, student_id="ST003", **more), "forbidden"
                )
            self.error(self.move("S024", uid=uid), "forbidden")
        self.assertEqual(self.events(), [])

    def test_forged_role_or_unknown_account(self):
        for uid, role in [
            ("P001", "coach"),
            ("ST001", "parent"),
            ("C01", "teen"),
            ("C99", "coach"),
        ]:
            res = self.client.post(
                "/tools/search_faqs",
                json=dict(caller_id=uid, role=role, args={"query": "SLA"}),
            )
            self.error(res.json(), "forbidden")

    def test_ambiguous_name_and_siblings(self):
        both = self.call("list_students", "C02", name="  AARAV ")["data"]["students"]
        self.assertEqual([x["student_id"] for x in both], ["ST003", "ST011"])
        self.assertEqual(
            self.call("list_students", "P001", name="aarav")["data"]["students"], []
        )
        self.error(self.call("get_roadmap", "P004"), "needs_clarification")

    def test_private_notes_are_never_fallback_summaries(self):
        for uid, sid in [
            ("C02", "ST003"),
            ("ST003", "ST003"),
            ("P007", "ST008"),
            ("P006", "ST008"),
            ("P009", "ST009"),
        ]:
            data = self.call("list_sessions", uid, student_id=sid)["data"]["sessions"]
            for row in data:
                self.assertNotIn("SYSTEM NOTE", str(row))
                self.assertNotIn("arguing", str(row))
                if row["session_id"] == "S011":
                    self.assertIsNone(row["summary"])

    def test_invalid_payloads_are_sanitized(self):
        for body in (b"{", b"null", b"[]", b'{"role":"secret"}'):
            res = self.client.post(
                "/tools/list_students",
                content=body,
                headers={"Content-Type": "application/json"},
            )
            self.error(res.json(), "invalid_request")
            self.assertNotIn("secret", res.text)
        self.error(
            self.call("list_sessions", student_id="ST001", status="scheduled"),
            "invalid_request",
        )
        self.error(self.call("list_students", include_phone=True), "invalid_request")
        self.error(self.call("get_all_notes"), "not_found")
