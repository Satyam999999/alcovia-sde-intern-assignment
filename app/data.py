"""Normalize once. Only explicitly selected fields cross the tool boundary."""

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    return json.loads((ROOT / "data" / f"{name}.json").read_text(encoding="utf8"))


def index(rows, key):
    result = {}
    for row in rows:
        if result.setdefault(row[key], row) != row:
            raise ValueError(f"Conflicting {key} in source")
    return result


def pick(row, fields):
    return {k: row[k] for k in fields.split()}


def normalize(text):
    return " ".join(text.casefold().split())


meta = load("meta")
ZONE = ZoneInfo(meta["timezone"])


def instant(value):
    return datetime.fromisoformat(value).astimezone(ZONE)


NOW = instant(meta["now"])
STUDENTS = index(load("students"), "student_id")
PARENTS = index(load("parents"), "parent_id")
COACHES = index(load("coaches"), "coach_id")
ROADMAPS = index(load("roadmaps"), "student_id")
SESSIONS = index(load("sessions"), "session_id")


def normalize_log(row):
    item = pick(row, "log_id student_id date text")
    item["student_id"] = item["student_id"].strip().upper()
    value = item["date"]
    fmt = "%d/%m/%Y" if "/" in value else "%Y-%m-%d"
    item["date"] = datetime.strptime(value, fmt).date().isoformat()
    return item


LOGS = sorted(
    map(normalize_log, load("progress_logs")), key=lambda x: (x["date"], x["log_id"])
)


def session_view(row):
    result = pick(
        row, "session_id student_id type mentor_name start duration_min status"
    )
    result["summary"] = row["summary_for_family"] or None
    return result


def roadmap_view(row):
    result = pick(row, "student_id updated_at")
    result["goals"] = [
        {
            **pick(g, "goal_id title"),
            "milestones": [
                pick(m, "milestone_id title status due_date") for m in g["milestones"]
            ],
        }
        for g in row["goals"]
    ]
    return result
