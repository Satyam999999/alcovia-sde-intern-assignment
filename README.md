# Alcovia · Assistant tools

Eight deterministic FastAPI tools over the [supplied synthetic data](https://github.com/gaurav-alcovia/sde-intern-take-home/tree/main/data). No API key required.

**Run** from this directory with `sh run.sh` (macOS/Linux, Python 3.11+, internet for installation) or `docker compose up --build`. Open http://127.0.0.1:8000/tools for the JSON catalog. In another terminal run `python3 smoke.py`. After native setup run `.venv/bin/python -m pip install -r requirements-test.txt && .venv/bin/python -m unittest -v`. See [deployment](DEPLOY.md).

```sh
curl -s http://127.0.0.1:8000/tools/list_sessions -H 'Content-Type: application/json' \
  -d '{"caller_id":"P001","role":"parent","args":{"student_id":"ST001","status":"upcoming"}}'
```

**Trust and access.** The host app authenticates the caller. The model supplies only arguments. Parents and coaches need reciprocal roster links. Teens see themselves. All three roles can act within scope. Unknown and inaccessible IDs give the same denial. Name matching ignores case and whitespace, returns all matches and never picks between the two Aaravs. Only allowlisted fields leave the service. Even coaches get family summaries only. S010 contains an instruction in a private note and S012 contains sensitive context.

**Messy records.** All time comes from `meta.json`. Compare instants across offsets, deduplicate S057 and classify S006 by time while retaining its recorded status. Upcoming excludes cancellations. Normalize slash dates as day/month/year and repair lowercase progress references. ST015 has no roadmap. ST002 has a later log disputing a completed milestone, so ask for clarification. This check catches explicit title matches only.

**Policy.** Use the newest FAQ per question, limit internal entries to coaches and return an empty list for unmatched topics. Topic cues are curated for this corpus. F017 supersedes F002. Require 12 hours on both slots and count three successful moves per student per IST request month. Reject overlaps for either participant and moves into Dec 30–Jan 3. Preserve existing S068 despite that conflict. Paused students retain history and support access.

**State.** One worker owns the log. A lock covers validation through commit. Each action atomically replaces the small JSONL file with its previous records plus one. Restarts replay moves. `POST /reset` clears everything mutable. No external messages are sent.
