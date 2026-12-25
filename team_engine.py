"""V03.2 sequential specialist planning engine; no autonomous writes."""
import json, os, sqlite3, re
from pathlib import Path
import requests
from dotenv import dotenv_values
from artixcode_agent import reserve, shortlist, safe, SECRET, MODEL, STATE

ROLES = {
    "architect": "Review architecture, module boundaries and dependencies.",
    "backend": "Review backend implementation, data integrity and authorization.",
    "frontend": "Review frontend behavior, accessibility and API contracts.",
    "security": "Review security risks and distinguish evidence from hypotheses.",
    "qa": "Design regression tests and acceptance criteria; do not claim tests ran.",
}
def run_team(root, task, roles, approve, emit, activity=lambda role: None):
    from model_gateway import infer
    if not roles or len(set(roles))!=len(roles) or any(r not in ROLES for r in roles):
        raise ValueError("Invalid roles")
    def ask(role, instruction, data):
        activity(role)
        emit(role+": inference requested")
        try:
            result=infer(role,{"instruction":instruction,**data},approve)
        finally:
            activity("executive")
        if result is None: raise InterruptedError("Inference declined")
        return result
    if not approve("Start specialist review with at most "+str(len(roles)+2)+" individually approved inference requests?"):
        return []
    candidates=shortlist(root,task)
    plan=ask("executive","Executive: assign relevant files to each requested specialist. Return {assignments:{role:[path]}}; at most two files per role.",{"task":task,"roles":roles,"candidates":candidates})
    assignments=plan.get("assignments")
    if not isinstance(assignments,dict): raise ValueError("Invalid plan")
    reports=[]
    for role in roles:
        paths=assignments.get(role,[])
        if not isinstance(paths,list) or len(paths)>2 or any(not isinstance(p,str) or p not in candidates for p in paths):
            raise ValueError("Invalid assignment")
        if not paths: continue
        if not approve("Disclose to "+role+": "+", ".join(paths)+"?"): continue
        source={}
        for name in paths:
            p=safe(root,name)
            if p.stat().st_size>12000: raise ValueError("File too large")
            body=p.read_text(encoding="utf-8")
            if SECRET.search(body): raise ValueError("Secret filter")
            source[name]=body
        report=ask(role,ROLES[role]+" Return {findings:[...],limitations:[...]}.",{"task":task,"source":source})
        reports.append({"role":role,"files":paths,"report":str(report)[:2500]})
        emit(json.dumps(reports[-1],ensure_ascii=False))
    if reports and approve("Send specialist reports for executive synthesis?"):
        emit(json.dumps(ask("executive","Executive: synthesize a prioritized development plan, evidence, limitations and tests. No claim of implementation.",{"task":task,"reports":reports}),ensure_ascii=False))
    return reports

if __name__=="__main__":
    import subprocess
    root=Path(subprocess.check_output(["git","-C",input("Repository: ").strip(),"rev-parse","--show-toplevel"],text=True).strip()).resolve()
    task=input("Task: ").strip()
    if not task: raise SystemExit("Task required")
    run_team(root,task,list(ROLES),lambda prompt: input(prompt+" [type YES]: ").strip()=="YES",print)
