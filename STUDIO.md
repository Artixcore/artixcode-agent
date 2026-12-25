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
