"""One locked read/check/commit cycle. The log is the only mutable state."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from uuid import uuid4

from pydantic import ValidationError

from . import catalog as models
from .data import (
    LOGS,
    NOW,
    ROADMAPS,
    ROOT,
    SESSIONS,
    STUDENTS,
    instant,
    normalize,
    pick,
    roadmap_view,
    session_view,
)
from .faq import search
from .policy import Refusal, check_move, check_roadmap, deny, scope


def arguments(name, values):
    if name not in models.TOOLS:
        raise Refusal("not_found", "Unknown tool. Consult GET /tools.")
    try:
        return models.TOOLS[name].model_validate(values)
    except ValidationError as exc:
        error = exc.errors()[0]
        if error["type"] == "missing" and error["loc"][0] in (
            "student_id",
            "session_id",
        ):
            raise Refusal(
                "needs_clarification", "Ask which student or session. Use an exact ID."
            )
        raise Refusal(
            "invalid_request",
            "Check the required fields, formats and values in GET /tools.",
        )


class Service:
    def __init__(self, directory: Path = ROOT):
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / "actions_log.jsonl"
        self.lock = Lock()
        self.events = []
        self.sessions = SESSIONS.copy()
        if self.path.exists():
            for line in self.path.read_text(encoding="utf8").splitlines():
                event = json.loads(line)
                self.events.append(event)
                if event["tool"] == "reschedule_session":
                    key = event["args"]["session_id"]
                    self.sessions[key] = {
                        **self.sessions[key],
                        "start": event["data"]["session"]["start"],
                    }

    def save(self, events):
        # Copy-on-write keeps a partial JSON line from becoming visible after a crash.
        with NamedTemporaryFile(
            "w", dir=self.path.parent, delete=False, encoding="utf8"
        ) as file:
            temp = Path(file.name)
            try:
                for event in events:
                    file.write(json.dumps(event) + "\n")
                file.flush()
                os.fsync(file.fileno())
                file.close()
                os.replace(temp, self.path)
            finally:
                temp.unlink(missing_ok=True)
        self.events = events

    def reset(self):
        with self.lock:
            self.save([])
            self.sessions = SESSIONS.copy()

    def call(self, name, call):
        allowed = scope(call)
        args = arguments(name, call.args)
        with self.lock:
            return self.execute(name, call, args, allowed)

    def execute(self, name, call, args, allowed):
        if name == "list_students":
            return {
                "students": [
                    pick(s, "student_id name grade coach_id status")
                    for sid, s in STUDENTS.items()
                    if sid in allowed and normalize(args.name) in normalize(s["name"])
                ]
            }
        if name == "search_faqs":
            return {"results": search(args.query, call.role)}

        if name == "reschedule_session":
            row = self.sessions.get(args.session_id)
            if not row:
                deny()  # Do not confirm whether an out-of-scope ID exists.
            sid = row["student_id"]
        else:
            sid = args.student_id
        if sid not in allowed:
            deny()

        if name == "list_sessions":
            rows = [x for x in self.sessions.values() if x["student_id"] == sid]
            if args.status == "upcoming":
                rows = [
                    x
                    for x in rows
                    if instant(x["start"]) > NOW and x["status"] == "scheduled"
                ]
            elif args.status == "past":
                rows = [x for x in rows if instant(x["start"]) <= NOW]
            return {
                "sessions": [
                    session_view(x)
                    for x in sorted(rows, key=lambda x: instant(x["start"]))
                ]
            }

        if name in ("get_progress", "get_roadmap"):
            entries = [
                x
                for x in LOGS
                if x["student_id"] == sid and x["date"] <= NOW.date().isoformat()
            ]
            if name == "get_roadmap":
                if sid not in ROADMAPS:
                    raise Refusal("not_found", "No roadmap has been recorded.")
                check_roadmap(ROADMAPS[sid], entries)
                return roadmap_view(ROADMAPS[sid])
            if args.since and args.to and args.since > args.to:
                raise Refusal(
                    "invalid_request", "The first date must precede or equal the last."
                )
            return {
                "entries": [
                    x
                    for x in entries
                    if (not args.since or args.since <= x["date"])
                    and (not args.to or x["date"] <= args.to)
                ]
            }

        if name == "reschedule_session":
            try:
                target = instant(args.new_datetime)
                check_move(row, target, self.sessions, self.events)
            except OverflowError:
                raise Refusal("invalid_request", "Date out of range.")
            moved = {**row, "start": target.isoformat()}
            data = {"session": session_view(moved)}
        elif name == "escalate_to_coach":
            data = {
                "task": {
                    "task_id": "T-" + uuid4().hex,
                    "student_id": sid,
                    "coach_id": STUDENTS[sid]["coach_id"],
                    "reason": args.reason,
                }
            }
        elif name == "log_feedback":
            data = {"feedback": {"feedback_id": "FB-" + uuid4().hex, "student_id": sid}}
        else:
            raise Refusal("not_found", "Unknown tool.")

        event = {
            "at": NOW.isoformat(),
            "tool": name,
            "caller_id": call.caller_id,
            "role": call.role,
            "student_id": sid,
            "args": args.model_dump(),
            "data": data,
        }
        self.save([*self.events, event])
        if name == "reschedule_session":
            self.sessions[args.session_id] = moved
        return data
