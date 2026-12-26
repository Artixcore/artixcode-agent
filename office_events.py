"""Bounded, session-local execution metadata. The caller holds the queue lock."""
from collections import deque
from datetime import datetime, timezone
from uuid import uuid4

ROLES = frozenset(("executive", "architect", "backend", "frontend", "security", "qa", "chat", "delivery"))
EVENTS = frozenset(("queued", "started", "assigned", "handoff", "approval_requested",
                    "approval_granted", "approval_declined", "approval_timed_out",
                    "approval_cancelled", "stop_requested", "finished", "failed", "cancelled"))
MODES = frozenset(("architecture", "audit", "security", "chat", "team", "proposal", "develop"))


class OfficeJournal:
    def __init__(self, capacity=256):
        self.stream = uuid4().hex
        self.events = deque(maxlen=capacity)
        self.seq = 0

    def record(self, key, job, kind, previous=None):
        if kind not in EVENTS:
            raise ValueError("Invalid office event")
        self.seq += 1
        # No prompt, file path, approval ID, exception details, or model output.
        self.events.append({
            "seq": self.seq,
            "at": datetime.now(timezone.utc).isoformat(),
            "job": key,
            "mode": job.get("mode") if job.get("mode") in MODES else None,
            "kind": kind,
            "role": job.get("role") if job.get("role") in ROLES else None,
            "from_role": previous if previous in ROLES else None,
        })

    def snapshot(self):
        return {"stream": self.stream, "latest": self.seq, "events": [dict(event) for event in self.events]}
