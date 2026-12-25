"""Local-only control plane. No shell or repository write endpoints."""
import os, sys, secrets, sqlite3, subprocess, threading, queue, uuid, json, datetime
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import uvicorn

BASE = Path(__file__).resolve().parent
STATE = Path.home()/".artixcode"
STATE.mkdir(exist_ok=True)
TOKEN = secrets.token_urlsafe(32)
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
jobs = {}
lock = threading.Lock()

def db():
    c = sqlite3.connect(STATE/"studio.sqlite3")
    c.execute("CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, path TEXT, message TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS repos(path TEXT PRIMARY KEY)")
    c.execute("CREATE TABLE IF NOT EXISTS history(id TEXT PRIMARY KEY, path TEXT, task TEXT, mode TEXT, status TEXT, log TEXT)")
    return c

@app.middleware("http")
async def guard(request: Request, call_next):
    if request.headers.get("host") != "127.0.0.1:8765":
        return JSONResponse({"detail":"Invalid host"},status_code=403)
    if request.url.path.startswith("/api/") and (request.headers.get("x-studio-token") != TOKEN or request.headers.get("origin") not in (None,"http://127.0.0.1:8765")):
        return JSONResponse({"detail":"Forbidden"},status_code=403)
    return await call_next(request)

@app.get("/")
def home():
    return FileResponse(BASE/"studio-ui"/"dist"/"index.html")

class Repo(BaseModel):
    path: str = Field(max_length=4096)
class Task(Repo):
    task: str = Field(min_length=1,max_length=8000)
    mode: str = "architecture"
class Reply(BaseModel):
    approval_id: str = ""
    value: str = Field(max_length=8000)

@app.get("/api/state")
def state():
    with db() as c:
        repos = [r[0] for r in c.execute("SELECT path FROM repos")]
    usage = []
    if (STATE/"state.sqlite3").exists():
        with sqlite3.connect(STATE/"state.sqlite3") as c:
            if c.execute("SELECT 1 FROM sqlite_master WHERE name='usage'").fetchone():
                usage = c.execute("SELECT day,SUM(amount) FROM usage GROUP BY day ORDER BY day DESC LIMIT 31").fetchall()
    with db() as c:
        history = [{"id":r[0],"path":r[1],"task":r[2],"mode":r[3],"status":r[4],"log":r[5]} for r in c.execute("SELECT * FROM history ORDER BY rowid DESC LIMIT 50")]
    with lock:
        return {"history":history,"repos":repos,"jobs":[{"id":k,"status":v["status"],"approval":v.get("approval"),"mode":v["mode"],"log":v["log"][-30000:]} for k,v in jobs.items()],"usage":usage}

@app.post("/api/repos")
def register(body: Repo):
    p = Path(body.path).expanduser().resolve()
    try:
        root = subprocess.check_output(["git","-C",str(p),"rev-parse","--show-toplevel"],text=True,timeout=10,stderr=subprocess.DEVNULL).strip()
    except (OSError,subprocess.SubprocessError):
        raise HTTPException(400,"Not a Git repository")
    with db() as c:
        c.execute("INSERT OR IGNORE INTO repos VALUES (?)",(root,))
    return {"path":root}

def worker(job, body, key):
    if body.mode in ("team","proposal"):
        return team_worker(job,body,key)
    try:
        p = subprocess.Popen([sys.executable,"-u",str(BASE/"artixcode_agent.py")],cwd=BASE,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding="utf-8",errors="replace",bufsize=1,env={**os.environ,"PYTHONIOENCODING":"utf-8"})
        with lock:
            job["process"]=p
            if job["cancel"].is_set():
                p.terminate()
        # Only fixed initial answers; all disclosure and budget approvals are manual.
        p.stdin.write(body.path+"\n"+body.task.replace("\r"," ").replace("\n"," ")+"\n")
        p.stdin.flush()
        while True:
            ch=p.stdout.read(1)
            if not ch: break
            with lock:
                job["log"]=(job["log"]+ch)[-30000:]
                job["prompt_seq"]=job.get("prompt_seq",0)+1
        code=p.wait()
        with lock: job["status"]="finished" if code==0 else "failed"
    except Exception:
        with lock: job["status"]="failed"
    finally:
        with lock:
            status, log = job["status"], job["log"]
        with db() as c:
            c.execute("UPDATE history SET status=?,log=? WHERE id=?",(status,log,key))

@app.post("/api/tasks")
def start(body: Task):
    if body.mode not in ("architecture","audit","security","chat","team","proposal"):
        raise HTTPException(400,"Read-only modes only")
    if any(x in body.path for x in "\r\n"):
        raise HTTPException(400,"Invalid path")
    with db() as c:
        if not c.execute("SELECT 1 FROM repos WHERE path=?",(body.path,)).fetchone():
            raise HTTPException(400,"Register repository first")
    with lock:
        if sum(j["status"] in ("running","queued") for j in jobs.values()) >= 5:
            raise HTTPException(409,"Queue full")
        key=uuid.uuid4().hex
        job={"status":"queued","log":"","mode":body.mode,"process":None,"answered":set(),"cancel":threading.Event(),"approval":None}
        jobs[key]=job
    with db() as c:
        c.execute("INSERT INTO history VALUES (?,?,?,?,?,?)",(key,body.path,body.task,body.mode,"queued",""))
    threading.Thread(target=queued_worker,args=(job,body,key),daemon=True).start()
    return {"id":key}

@app.post("/api/tasks/{key}/reply")
def reply(key: str, body: Reply):
    with lock:
        j=jobs.get(key)
        if j and j["mode"] in ("team","proposal") and j["status"]=="running" and j.get("approval"):
            if body.approval_id != j["approval"]["id"]:
                raise HTTPException(409,"Stale approval")
            j["decision"]=body.value=="YES"
            j["approval"]=None
            j["wake"].set()
            return {"ok":True}
        if not j or j["status"]!="running" or not j["process"]:
            raise HTTPException(409,"No active process")
        log=j["log"]
        # Only respond to known read-only CLI prompts. Never accept arbitrary stdin.
        prompts=["Allow selected source disclosure to Cloudflare and up to 12 API requests? [type YES]: ","Send selected source files for read-only analysis? [type YES]: ","Inspect another batch? [type YES]: "]
        tail=log.splitlines()[-1] if log.splitlines() else ""
        if tail.startswith("Allow estimated gross budget ") and tail.endswith(" [type YES]: "):
            value="YES" if body.value=="YES" else "NO"
        elif tail.endswith("Mode [auto/chat/audit/architecture/security/develop/fix/test/refactor]: "):
            value=j["mode"]
        elif any(tail.endswith(x) for x in prompts):
            value="YES" if body.value=="YES" else "NO"
        else:
            raise HTTPException(409,"No recognized approval prompt")
        marker=(j.get("prompt_seq",0),tail)
        if marker in j["answered"]: raise HTTPException(409,"Already answered")
        j["answered"].add(marker)
        j["process"].stdin.write(value+"\n")
        j["process"].stdin.flush()
    return {"ok":True}

@app.post("/api/tasks/{key}/stop")
def stop(key: str):
    with lock:
        j=jobs.get(key)
        if not j or j["status"] not in ("running","queued"): raise HTTPException(409,"Not running")
        j["cancel"].set()
        if j.get("wake"): j["wake"].set()
        if j["process"]: j["process"].terminate()
    return {"ok":True}

execution_lock = threading.Lock()

def queued_worker(job,body,key):
    with execution_lock:
        with lock:
            cancelled=job["cancel"].is_set()
            job["status"]="cancelled" if cancelled else "running"
        if not cancelled:
            worker(job,body,key)
        with lock:
            if job["cancel"].is_set(): job["status"]="cancelled"
            status,log=job["status"],job["log"]
        with db() as c:
            c.execute("UPDATE history SET status=?,log=? WHERE id=?",(status,log,key))

def team_worker(job,body,key):
    from team_engine import run_team, ROLES
    def emit(message):
        with lock:
            job["log"]=(job["log"]+str(message)+"\n")[-30000:]
        if job["cancel"].is_set(): raise InterruptedError()
    def approve(prompt):
        if job["cancel"].is_set(): raise InterruptedError()
        wake=threading.Event()
        with lock:
            job["wake"]=wake
            job["approval"]={"id":uuid.uuid4().hex,"prompt":prompt}
            job["decision"]=False
        wake.wait(300)
        with lock:
            job["approval"]=None
            decision=job["decision"]
        if job["cancel"].is_set(): raise InterruptedError()
        return decision
    try:
        if body.mode == "proposal":
            from proposal_engine import propose
            propose(Path(body.path),body.task,approve,emit)
        else:
            run_team(Path(body.path),body.task,list(ROLES),approve,emit)
        with lock: job["status"]="finished"
    except Exception as exc:
        with lock:
            job["status"]="failed"
            job["log"]=(job["log"]+"\nTeam stopped: "+type(exc).__name__)[-30000:]

class Note(Repo):
    message: str = Field(min_length=1,max_length=8000)

@app.post("/api/notes")
def save_note(body: Note):
    registered(body.path)
    with db() as c:
        c.execute("INSERT INTO notes(path,message) VALUES (?,?)",(body.path,body.message))
    return {"ok":True}

@app.post("/api/notes/list")
def notes(body: Repo):
    registered(body.path)
    with db() as c:
        return {"messages":[r[0] for r in c.execute("SELECT message FROM notes WHERE path=? ORDER BY id DESC LIMIT 50",(body.path,))]}

class Browse(Repo):
    file: str = Field(default="",max_length=4096)

def registered(path):
    with db() as c:
        if not c.execute("SELECT 1 FROM repos WHERE path=?",(path,)).fetchone():
            raise HTTPException(400,"Register repository first")
    return Path(path).resolve()

@app.post("/api/tree")
def tree(body: Repo):
    from artixcode_agent import safe, SECRET
    root = registered(body.path)
    names = subprocess.check_output(["git","-C",str(root),"ls-files","-z"],encoding="utf-8",timeout=15).split("\0")
    visible=[]
    for name in names:
        try:
            p=safe(root,name)
            if p.is_file() and p.stat().st_size<=12000 and not SECRET.search(p.read_text(encoding="utf-8")):
                visible.append(name)
        except (ValueError,OSError):
            continue
    return {"files":visible[:5000]}

@app.post("/api/file")
def file(body: Browse):
    from artixcode_agent import safe, SECRET
    root=registered(body.path)
    try:
        p=safe(root,body.file)
        subprocess.check_call(["git","-C",str(root),"ls-files","--error-unmatch","--",body.file],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
        if not p.is_file() or p.stat().st_size>12000:
            raise ValueError()
        content=p.read_text(encoding="utf-8")
        if SECRET.search(content): raise ValueError()
    except (ValueError,OSError,subprocess.SubprocessError):
        raise HTTPException(400,"File unavailable or blocked")
    return {"content":content}

@app.post("/api/git")
def git_status(body: Repo):
    root=registered(body.path)
    def run(*args):
        return subprocess.check_output(["git","-C",str(root),*args],encoding="utf-8",errors="replace",timeout=15)[:30000]
    return {"branch":run("branch","--show-current"),"status":run("status","--short"),"branches":run("branch","--list","artixcode/*"),"diff":run("diff","--no-ext-diff","--no-textconv","--stat")}

if (BASE/"studio-ui"/"dist"/"assets").is_dir():
    app.mount("/assets",StaticFiles(directory=BASE/"studio-ui"/"dist"/"assets"),name="assets")

if __name__=="__main__":
    print("Open http://127.0.0.1:8765 and paste this session token into Studio:",TOKEN,flush=True)
    uvicorn.run(app,host="127.0.0.1",port=8765,access_log=False)
