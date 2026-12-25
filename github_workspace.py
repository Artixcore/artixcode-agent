"""Explicit user-driven clone using Git Credential Manager, never the Studio PAT."""
import os
import re
import subprocess
import threading
from pathlib import Path
from contextlib import closing
from fastapi import HTTPException
from pydantic import BaseModel, Field
from github_connection import credential, github

_lock = threading.Lock()
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}")

class ImportRepo(BaseModel):
    name: str = Field(max_length=140)

def install(app, db, state):
    @app.post("/api/github/import")
    def import_repo(body: ImportRepo):
        if not NAME.fullmatch(body.name) or body.name.split("/")[1] in (".", ".."):
            raise HTTPException(400, "Invalid repository name")
        token = credential()
        if not token:
            raise HTTPException(400, "Connect GitHub first")
        info = github("/repos/" + body.name, token)
        if info.get("full_name", "").lower() != body.name.lower():
            raise HTTPException(400, "Repository identity mismatch")
        owner, name = body.name.split("/")
        if name.endswith(".") or name.split(".")[0].upper() in {"CON","PRN","AUX","NUL",*[f"COM{i}" for i in range(1,10)],*[f"LPT{i}" for i in range(1,10)]}:
            raise HTTPException(400, "Unsupported local directory name")
        if not _lock.acquire(blocking=False):
            raise HTTPException(409, "Another import is running")
        try:
            base = Path(state).resolve() / "repositories"
            parent = base / owner
            target = parent / name
            if base.is_symlink() or parent.is_symlink() or target.exists() or target.is_symlink():
                raise HTTPException(409, "Destination already exists or is unsafe")
            parent.mkdir(parents=True, exist_ok=True)
            if parent.resolve() != parent:
                raise HTTPException(400, "Unsafe destination")
            env = {k:v for k,v in os.environ.items() if not k.upper().startswith("GIT_")}
            env.update({"GIT_TERMINAL_PROMPT":"0","GCM_INTERACTIVE":"never","GIT_LFS_SKIP_SMUDGE":"1"})
            try:
                subprocess.run(["git","-c","core.hooksPath="+os.devnull,"-c","protocol.file.allow=never","-c","protocol.ext.allow=never","clone","--no-recurse-submodules","--","https://github.com/"+body.name+".git",str(target)],env=env,check=True,timeout=180,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            except (OSError, subprocess.SubprocessError):
                raise HTTPException(400, "Clone failed. Configure Git Credential Manager separately; inspect destination before retrying.")
            root = subprocess.check_output(["git","-C",str(target),"rev-parse","--show-toplevel"],env=env,encoding="utf-8",timeout=10).strip()
            with closing(db()) as conn, conn:
                conn.execute("INSERT OR IGNORE INTO repos VALUES (?)",(root,))
            return {"path":root,"branch":info.get("default_branch")}
        finally:
            _lock.release()
