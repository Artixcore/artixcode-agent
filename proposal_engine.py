"""Local proposal preview: generate bounded edits, show diff, never execute."""
import difflib, json, subprocess
from pathlib import Path
from artixcode_agent import safe, SECRET, shortlist
from model_gateway import infer

def propose(root, task, approve, emit, for_execution=False):
    root=Path(root).resolve()
    def git(*args):
        return subprocess.check_output(["git","-C",str(root),*args],encoding="utf-8",timeout=15)
    if git("status","--porcelain"):
        raise ValueError("Repository must be clean")
    base=git("rev-parse","HEAD").strip()
    candidates=shortlist(root,task)
    plan=infer("plan",{"task":task,"candidates":candidates,"contract":"Return {files:[path]} with at most two existing paths."},approve)
    if plan is None: return
    paths=plan.get("files")
    if not isinstance(paths,list) or not 1<=len(paths)<=2 or any(not isinstance(p,str) or p not in candidates for p in paths) or len(set(paths))!=len(paths):
        raise ValueError("Invalid selection")
    source={}
    for name in paths:
        p=safe(root,name)
        if p.stat().st_size>12000: raise ValueError("File too large")
        source[name]=p.read_text(encoding="utf-8")
        if SECRET.search(source[name]): raise ValueError("Secret filter")
    emit("Selected files: "+", ".join(paths))
    if not approve("Disclose these selected source files?"): return
    result=infer("code",{"task":task,"source":source,"contract":"Return {edits:[{path,content}]} with complete replacement text for existing selected files only."},approve)
    if result is None: return
    edits=result.get("edits")
    if not isinstance(edits,list) or not 1<=len(edits)<=2: raise ValueError("Invalid edits")
    seen=set()
    for edit in edits:
        if not isinstance(edit,dict): raise ValueError("Invalid edit")
        name=edit.get("path")
        body=edit.get("content")
        if not isinstance(name,str) or name not in source or name in seen or not isinstance(body,str) or len(body.encode())>12000 or SECRET.search(body):
            raise ValueError("Unsafe edit")
        seen.add(name)
    if git("rev-parse","HEAD").strip()!=base or git("status","--porcelain"):
        raise ValueError("Repository changed during proposal")
    for edit in edits:
        name=edit["path"]
        if safe(root,name).read_text(encoding="utf-8")!=source[name]:
            raise ValueError("Source changed")
        emit("".join(difflib.unified_diff(source[name].splitlines(True),edit["content"].splitlines(True),fromfile="a/"+name,tofile="b/"+name)))
    emit("Preview only. No files written, tests run, or commits created.")
    if for_execution:
        return {"base":base,"edits":edits}
