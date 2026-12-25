"""Controlled publishing for trusted synthetic Python repositories only."""
import os
import re
import subprocess
import requests
from pathlib import Path
from github_connection import credential, github
from proposal_engine import propose
from execution_engine import qualify

def develop(root, task, image, approve, emit):
    root = Path(root).resolve()
    def git(*args):
        return subprocess.check_output(["git","-c","core.hooksPath="+os.devnull,"-C",str(root),*args],encoding="utf-8",timeout=120,stderr=subprocess.DEVNULL).strip()
    if (root/"artisan").exists() or (root/"package.json").exists():
        raise ValueError("Only trusted synthetic Python projects supported")
    if not approve("Confirm this is a trusted synthetic Python repository in a disposable environment, with no production data or credentials?"):
        return
    proposal = propose(root,task,approve,emit,for_execution=True)
    if not proposal:
        return
    branch = qualify(root,proposal["edits"],image,approve,emit,expected_base=proposal["base"])
    if not branch:
        return
    token = credential()
    if not token:
        emit("Local commit retained; connect GitHub before publishing.")
        return
    origin = git("remote","get-url","origin")
    match = re.fullmatch(r"https://github\.com/([A-Za-z0-9-]+/[A-Za-z0-9_.-]+?)(?:\.git)?",origin)
    if not match:
        raise ValueError("Only canonical HTTPS GitHub origin supported")
    name = match.group(1)
    info = github("/repos/"+name,token)
    if info["full_name"].lower()!=name.lower() or info.get("archived"):
        raise ValueError("Remote identity mismatch or archived repository")
    base = info["default_branch"]
    if not re.fullmatch(r"artixcode/qualified-[a-f0-9]{12}",branch) or branch==base:
        raise ValueError("Unsafe publishing branch")
    commit = git("rev-parse","refs/heads/"+branch)
    if git("rev-parse",commit+"^") != proposal["base"]:
        raise ValueError("Commit parent mismatch")
    remote_base = github("/repos/"+name+"/commits/"+requests.utils.quote(base,safe=""),token)["sha"]
    if remote_base != proposal["base"]:
        emit("Local commit retained; remote default branch differs from proposal base.")
        return
    if not approve("Push reviewed commit "+commit+" to "+name+" as "+branch+" using local Git credentials?"):
        return
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update({"GIT_TERMINAL_PROMPT":"0","GCM_INTERACTIVE":"never"})
    subprocess.run(["git","-c","core.hooksPath="+os.devnull,"-c","push.followTags=false","-c","protocol.file.allow=never","-c","protocol.ext.allow=never","-C",str(root),"push","--porcelain","--no-follow-tags","--force-with-lease=refs/heads/"+branch+":","https://github.com/"+name+".git",commit+":refs/heads/"+branch],env=env,check=True,timeout=120,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    emit("Feature branch pushed: "+branch)
    if not approve("Create draft pull request from "+branch+" into "+base+" on "+name+"?"):
        return
    with requests.post("https://api.github.com/repos/"+name+"/pulls",headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"},json={"title":"Artixcode: reviewed proposal","head":branch,"base":base,"draft":True,"body":"Generated proposal; isolated Python test command completed. Human review required."},timeout=30,allow_redirects=False) as response:
        if response.status_code!=201:
            emit("Branch retained; draft PR creation failed (HTTP "+str(response.status_code)+").")
            return
        emit("Draft PR: "+response.json()["html_url"])
