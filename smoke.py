"""Read-only checks against a running instance using the synthetic data."""

import json
import os
from urllib.request import Request, urlopen

url = os.getenv("BASE_URL", "http://127.0.0.1:8000").rstrip("/")
headers = {"Content-Type": "application/json"}
if token := os.getenv("SERVICE_TOKEN"):
    headers["Authorization"] = "Bearer " + token


def request(path, body=None):
    payload = json.dumps(body).encode() if body is not None else None
    with urlopen(
        Request(url + path, data=payload, headers=headers), timeout=10
    ) as response:
        return json.load(response)


assert request("/health")["ok"]
assert len(request("/tools")) == 8


def sessions(sid):
    return request(
        "/tools/list_sessions",
        {
            "caller_id": "P001",
            "role": "parent",
            "args": {"student_id": sid, "status": "upcoming"},
        },
    )


result = sessions("ST001")
assert result["ok"] and all(
    s["student_id"] == "ST001" for s in result["data"]["sessions"]
)
assert sessions("ST002")["error"]["code"] == "forbidden"
print("Passed: health, eight tools, linked student, unrelated student denied.")
