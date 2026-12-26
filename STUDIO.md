# Artixcode Studio V03.0 preview

From repository root on Windows Git Bash:
```bash
source venv/Scripts/activate
pip install -r requirements-studio.txt
cd studio-ui
npm install
npm run build
cd ..
python studio.py
```
Open http://127.0.0.1:8765 and enter the session token printed in the terminal. Register a clean local Git repository. Choose a read-only mode, start a task, and approve each CLI prompt. The mode prompt is answered with the selected read-only mode when you click continue. Stop terminates the CLI process. Keep the server local; do not expose it through a tunnel. Existing .env stays in the repository root and is never served by the UI. Do not enter secrets in task text.

Repository registrations persist in ~/.artixcode/studio.sqlite3. Estimated gross API reservations are read from the CLI database. Task logs are in memory, not persistent. Polling is used instead of WebSockets. No edit, test, push or shell endpoint is exposed. One task at a time. This preview is not a sandbox, and the CLI still sends approved source to Cloudflare. Free quota is not guaranteed. No paid infrastructure required. Node dependencies are not locked yet; review before installation. Live integration and security tests remain pending.

## V05.0A virtual office

Open **Office** from the navigation rail or command palette. Studio mode remains
the default and the original Command center, settings and mission composer are
unchanged in purpose. Select a department to view its current assignment, open
Mission control for existing human approvals, or open the normal task composer.
The Delivery department represents proposal/development workflows, not a new
autonomous coding agent. Marketing and sales are not implemented by this engine.

Office state comes from the authenticated local task queue. Queued, cancelled,
finished and failed tasks never illuminate an assigned room. Approval state
takes precedence. Disconnection clears telemetry; unknown roles are unassigned.
Assignment is not a model-inference indicator or a test result. Existing queue
serialization, credential protection and explicit approvals still apply.

The original procedural CSS campus uses no WebGL, textures, external graphics,
or new runtime dependencies. Reduced-motion preferences disable animation;
the layout reflows to fewer columns when the workspace gets narrower.

Offline qualification:
```bash
cd studio-ui
npm ci
npm run build
node --test office-telemetry.test.js
cd ..
python -m unittest -v test_provider_gateway test_vault_stream test_office_telemetry
python qualify_studio.py
```
The Studio auth qualification needs Windows Credential Manager in ordinary use;
Linux qualification must use an isolated synthetic vault in a test process.
No live provider calls or GitHub publishing are made by these tests.
