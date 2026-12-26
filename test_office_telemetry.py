"""Offline job telemetry tests; no provider or GitHub calls."""
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from secure_vault import Vault
import studio
from studio import Task

class OfficeTelemetryTests(unittest.TestCase):
    def test_authenticated_state_and_role_assignment(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(studio, "STATE", Path(temp)), patch.object(studio, "jobs", {}), patch.object(studio, "initialize", return_value=Vault(b"x"*32)), TestClient(studio.app, base_url="http://127.0.0.1:8765") as client:
            self.assertEqual(client.get("/api/state").status_code, 403)
            headers = {"X-Studio-Token": studio.TOKEN}
            self.assertEqual(client.get("/api/state", headers={**headers, "Origin":"https://example.invalid"}).status_code, 403)
            for mode, role, target in (("proposal", "delivery", "proposal_engine.propose"), ("develop", "delivery", "development_engine.develop"), ("chat", "chat", "model_gateway.infer")):
                job = {"status":"running", "mode":mode, "log":"", "cancel":threading.Event()}
                studio.jobs[mode] = job
                def observe(*args, **kwargs):
                    response = client.get("/api/state", headers=headers)
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.headers["Cache-Control"], "no-store")
                    item = next(j for j in response.json()["jobs"] if j["id"] == mode)
                    self.assertEqual(item["role"], role)
                    self.assertEqual(item["status"], "running")
                    return None
                with patch(target, side_effect=observe) as mocked:
                    studio.team_worker(job, Task(path=temp, task="Synthetic test", mode=mode), mode)
                    mocked.assert_called_once()
                self.assertEqual(job["status"], "finished")
