"""Opt-in local execution preview. Only synthetic, trusted Python repositories.
Docker is defense in depth, not a guarantee against hostile code.
"""
import os, re, subprocess, tempfile, uuid, hashlib, json
from pathlib import Path
from artixcode_agent import safe, SECRET

def run(args, cwd, timeout=120):
    return subprocess.check_output(args,cwd=cwd,stderr=subprocess.STDOUT,encoding="utf-8",errors="replace",timeout=timeout)

def qualify(root, edits, image, approve, emit, expected_base=None):
    root=Path(root).resolve()
    if not re.fullmatch(r"python@sha256:[a-f0-9]{64}",image):
        raise ValueError("Use a locally available digest-pinned Python image")
    def git(*args, cwd=root):
        return run(["git","-c","core.hooksPath="+os.devnull,*args],cwd)
    if git("status","--porcelain").strip(): raise ValueError("Clean repository required")
    base=git("rev-parse","HEAD").strip()
    if expected_base is not None and base != expected_base: raise ValueError("Proposal base changed")
    if not isinstance(edits,list) or not 1<=len(edits)<=3: raise ValueError("Invalid edits")
    seen=set()
    for e in edits:
        name=e["path"]; body=e["content"]
        if not isinstance(name,str) or name in seen or not isinstance(body,str) or len(body.encode())>12000 or SECRET.search(body):
            raise ValueError("Invalid edit")
        if not re.fullmatch(r"[A-Za-z0-9_./-]+",name) or any(part in ("",".","..") or part.startswith(".") for part in name.split("/")):
            raise ValueError("Unsafe path")
        safe(root,name)
        seen.add(name)
    if not approve("Create temporary worktree for reviewed proposal?"): return
    with tempfile.TemporaryDirectory(prefix="artix-") as temp:
        work=Path(temp)/"work"
        git("worktree","add","--detach",str(work),base)
        try:
            for e in edits:
                p=safe(work,e["path"])
                if p.exists() and not p.is_file(): raise ValueError("Not a regular file")
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_text(e["content"],encoding="utf-8")
            git("add","--",*sorted(seen),cwd=work)
            git("diff","--cached","--check",cwd=work)
            diff=git("diff","--cached","--no-ext-diff","--no-textconv",cwd=work)
            if not diff.strip(): raise ValueError("No changes")
            emit(diff)
            if not approve("Approve exact staged diff for synthetic Python tests?"): return
            # Export only tracked snapshot, without .git, host credentials or ignored files.
            snapshot=Path(temp)/"snapshot"
            snapshot.mkdir()
            names=git("ls-files","-z",cwd=work).split("\0")
            total=0
            for name in names:
                if not name: continue
                p=work/name
                if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(work.resolve()):
                    raise ValueError("Unsupported tracked entry")
                if any(part.startswith(".") or part.lower() in {"secrets","credentials","storage","vendor","node_modules"} for part in Path(name).parts):
                    continue
                if p.suffix.lower() not in {".py",".txt",".json",".toml",".ini",".cfg"}: continue
                data=p.read_bytes()
                total+=len(data)
                if total>20_000_000 or SECRET.search(data.decode("utf-8")): raise ValueError("Snapshot filter")
                target=snapshot/name
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(data)
            if not any(snapshot.rglob("test*.py")): raise ValueError("No Python tests discovered in snapshot")
            if not approve("Run offline Docker unittest discovery using local pinned image?"): return
            container="artix-test-"+uuid.uuid4().hex
            try:
                output=run(["docker","run","--name",container,"--rm","--pull=never","--network=none","--read-only","--cap-drop=ALL","--security-opt=no-new-privileges","--user=65534:65534","--memory=512m","--cpus=1","--pids-limit=64","--tmpfs","/tmp:rw,noexec,nosuid,size=64m","--mount",f"type=bind,source={snapshot},target=/src,readonly","--workdir=/src","--env","PYTHONDONTWRITEBYTECODE=1",image,"python","-m","unittest","discover","-v"],root,180)
                emit(output[-12000:])
                if not re.search(r"Ran [1-9][0-9]* tests?",output): raise ValueError("No executed tests reported")
            finally:
                subprocess.run(["docker","rm","-f",container],cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
            if git("diff","--cached","--no-ext-diff","--no-textconv",cwd=work)!=diff or git("diff","--name-only",cwd=work):
                raise ValueError("Staged changes altered")
            emit("Test command exited successfully; human security review still required.")
            if not approve("Retain reviewed changes as a local feature branch commit?"): return
            branch="artixcode/qualified-"+uuid.uuid4().hex[:12]
            git("switch","-c",branch,cwd=work)
            git("-c","commit.gpgsign=false","commit","-m","Artixcode: reviewed proposal",cwd=work)
            emit("Local branch: "+branch+". No remote push or PR created.")
            return branch
        finally:
            git("worktree","remove","--force",str(work))

if __name__=="__main__":
    root=input("Trusted synthetic Python repository: ").strip()
    proposal=Path(input("Local JSON edits file: ").strip())
    image=input("Local Python image digest (python@sha256:...): ").strip()
    qualify(root,json.loads(proposal.read_text(encoding="utf-8")),image,lambda p:input(p+" [type YES]: ")=="YES",print)
