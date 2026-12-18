"""Access checks and business rules shared across all callers."""

import re
from datetime import timedelta

from .data import COACHES, NOW, PARENTS, STUDENTS, instant


class Refusal(Exception):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def deny():
    raise Refusal("forbidden", "This identity cannot access that resource.")


def scope(call):
    uid = call.caller_id
    if call.role == "teen":
        if uid not in STUDENTS:
            deny()
        return {uid}
    account = (PARENTS if call.role == "parent" else COACHES).get(uid)
    if not account:
        deny()
    # Require both directions of a link. A stale roster cannot expand access.
    return {
        sid
        for sid, student in STUDENTS.items()
        if sid in account["student_ids"]
        and (
            uid in student["parent_ids"]
            if call.role == "parent"
            else uid == student["coach_id"]
        )
    }


def check_roadmap(row, entries):
    # Only flag explicit negative evidence tied to the exact milestone title.
    for goal in row["goals"]:
        for m in goal["milestones"]:
            if m["status"] != "done":
                continue
            title = re.escape(m["title"])
            for entry in entries:
                if entry["date"] > row["updated_at"] and re.search(
                    rf"""['"]?{title}['"]?\s+(?:is\s+)?(?:still pending|pending|not submitted|incomplete)\b""",
                    entry["text"],
                    re.I,
                ):
                    raise Refusal(
                        "needs_clarification",
                        f"Roadmap marks '{m['title']}' done but a later update disputes it. Ask the coach to verify.",
                    )


def closed(day):
    return (day.month, day.day) >= (12, 30) or (day.month, day.day) <= (1, 3)


def check_move(row, target, sessions, events):
    sid = row["student_id"]
    start = instant(row["start"])
    if (
        STUDENTS[sid]["status"] != "active"
        or row["status"] != "scheduled"
        or start <= NOW
    ):
        raise Refusal(
            "invalid_request",
            "Only future scheduled sessions for active students can move.",
        )
    if min(start, target) < NOW + timedelta(hours=12):
        raise Refusal(
            "invalid_request", "Both times require at least 12 hours of notice."
        )
    if target == start:
        raise Refusal("invalid_request", "That is already the session time.")
    end = target + timedelta(minutes=row["duration_min"])
    if closed(target) or closed(end - timedelta(microseconds=1)):
        raise Refusal(
            "invalid_request",
            "Choose a time outside the winter break, Dec 30 through Jan 3 IST.",
        )
    changes = sum(
        e["tool"] == "reschedule_session"
        and e["student_id"] == sid
        and e["at"][:7] == NOW.isoformat()[:7]
        for e in events
    )
    if changes >= 3:
        raise Refusal(
            "invalid_request", "Monthly limit reached. Offer coach follow-up."
        )
    for other in sessions.values():
        if other["session_id"] == row["session_id"] or other["status"] != "scheduled":
            continue
        if sid != other["student_id"] and row["mentor_id"] != other["mentor_id"]:
            continue
        other_start = instant(other["start"])
        if (
            target < other_start + timedelta(minutes=other["duration_min"])
            and other_start < end
        ):
            raise Refusal(
                "invalid_request", "Time unavailable. Ask for a different slot."
            )
