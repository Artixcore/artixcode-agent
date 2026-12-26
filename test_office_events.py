"""Synthetic event qualification, isolated from model calls and credentials."""
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from office_events import OfficeJournal
from secure_vault import Vault
import studio


class JournalTests(unittest.TestCase):
    def test_bounded_metadata_and_copy(self):
        journal=OfficeJournal(capacity=2)
        job={"mode":"team","role":"backend","log":"synthetic-private","approval":{"prompt":"private","id":"secret"}}
        journal.record("job",job,"queued")
        journal.record("job",job,"handoff","executive")
        journal.record("job",job,"finished")
        snap=journal.snapshot()
        self.assertEqual([e["seq"] for e in snap["events"]],[2,3])
        self.assertEqual(snap["events"][0]["from_role"],"executive")
        self.assertNotIn("private",str(snap))
        self.assertNotIn("secret",str(snap))
        snap["events"][0]["role"]="tampered"
        self.assertEqual(journal.snapshot()["events"][0]["role"],"backend")
        self.assertNotEqual(journal.stream,OfficeJournal().stream)

    def test_real_worker_events_and_approval(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(studio,"STATE",Path(temp)), patch.object(studio,"jobs",{}), patch.object(studio,"office_journal",OfficeJournal()), patch.object(studio,"initialize",return_value=Vault(b"x"*32)), TestClient(studio.app,base_url="http://127.0.0.1:8765") as client:
            headers={"X-Studio-Token":studio.TOKEN}
            self.assertEqual(client.get("/api/state").status_code,403)
            self.assertEqual(client.get("/api/state",headers={**headers,"Origin":"https://invalid.example"}).status_code,403)
            # Register fixture path in the isolated DB, no actual Git or model calls.
            with studio.db() as c:
                c.execute("INSERT INTO repos VALUES (?)",(temp,))
            waiting=threading.Event()
            finished=threading.Event()
            def team(root,task,roles,approve,emit,activity):
                activity("backend")
                activity("backend")
                self.assertTrue(approve("synthetic approval"))
                activity("executive")
                activity("qa")
                activity("executive")
                finished.set()
            real_record=studio.office_journal.record
            def record(key,job,kind,previous=None):
                real_record(key,job,kind,previous)
                if kind=="approval_requested": waiting.set()
            with patch("team_engine.run_team",side_effect=team), patch.object(studio.office_journal,"record",side_effect=record):
                r=client.post("/api/tasks",headers=headers,json={"path":temp,"task":"private task","mode":"team"})
                self.assertEqual(r.status_code,200)
                key=r.json()["id"]
                self.assertTrue(waiting.wait(5))
                state=client.get("/api/state",headers=headers).json()
                job=next(j for j in state["jobs"] if j["id"]==key)
                self.assertEqual(job["role"],"backend")
                self.assertEqual(client.post(f"/api/tasks/{key}/reply",headers=headers,json={"approval_id":"stale","value":"YES"}).status_code,409)
                self.assertEqual(client.post(f"/api/tasks/{key}/reply",headers=headers,json={"approval_id":job["approval"]["id"],"value":"YES"}).status_code,200)
                self.assertTrue(finished.wait(5))
                # Acquire the serialization lock after the worker has persisted terminal state.
                with studio.execution_lock: pass
                response=client.get("/api/state",headers=headers)
                self.assertEqual(response.headers["Cache-Control"],"no-store")
                office=response.json()["office"]
                self.assertEqual([e["kind"] for e in office["events"]],["queued","started","assigned","handoff","approval_requested","approval_granted","handoff","handoff","handoff","finished"])
                self.assertNotIn("private task",str(office))
                self.assertNotIn("synthetic approval",str(office))
                self.assertEqual([e["seq"] for e in office["events"]],list(range(1,11)))

    def test_stop_queued_task_no_false_start(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(studio,"STATE",Path(temp)), patch.object(studio,"jobs",{}), patch.object(studio,"office_journal",OfficeJournal()), patch.object(studio,"initialize",return_value=Vault(b"x"*32)), TestClient(studio.app,base_url="http://127.0.0.1:8765") as client:
            headers={"X-Studio-Token":studio.TOKEN}
            with studio.db() as c: c.execute("INSERT INTO repos VALUES (?)",(temp,))
            terminal=threading.Event()
            record=studio.office_journal.record
            def observe(key,job,kind,previous=None):
                record(key,job,kind,previous)
                if kind=="cancelled": terminal.set()
            with patch.object(studio.office_journal,"record",side_effect=observe), patch.object(studio,"worker") as worker:
                with studio.execution_lock:
                    key=client.post("/api/tasks",headers=headers,json={"path":temp,"task":"synthetic","mode":"team"}).json()["id"]
                    self.assertEqual(client.post(f"/api/tasks/{key}/stop",headers=headers,json={}).status_code,200)
                    self.assertEqual(client.post(f"/api/tasks/{key}/stop",headers=headers,json={}).status_code,200)
                self.assertTrue(terminal.wait(5))
                with studio.execution_lock: pass
                self.assertEqual([e["kind"] for e in studio.office_journal.snapshot()["events"]],["queued","stop_requested","cancelled"])
                worker.assert_not_called()
