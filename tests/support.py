import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from app.main import create_app


class Case(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.client = TestClient(create_app(self.root))
        self.addCleanup(self.client.close)

    def events(self):
        path = self.root / "actions_log.jsonl"
        return (
            [json.loads(line) for line in path.read_text().splitlines()]
            if path.exists()
            else []
        )

    def call(self, tool, uid="ST001", **args):
        role = {"S": "teen", "P": "parent", "C": "coach"}[uid[0]]
        return self.client.post(
            "/tools/" + tool, json={"role": role, "caller_id": uid, "args": args}
        ).json()

    def error(self, response, code):
        self.assertFalse(response["ok"], response)
        self.assertEqual(response["error"]["code"], code)

    def move(self, session="S001", time="2026-12-25T17:00:00+05:30", uid="P001"):
        return self.call(
            "reschedule_session", uid, session_id=session, new_datetime=time
        )
