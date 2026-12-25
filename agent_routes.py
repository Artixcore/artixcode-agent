"""Explicit local model assignments. Prices are operator supplied USD per million tokens."""
import sqlite3, math
from pydantic import BaseModel, Field
from artixcode_agent import STATE
from provider_settings import PROVIDERS
ROLES=("chat","architect","backend","frontend","security","qa","executive","plan","code","summarize")
class Assignment(BaseModel):
    role:str
    provider:str
    model:str=Field(min_length=1,max_length=200)
    input_price:float
    output_price:float
    context:int=Field(ge=4096,le=2000000)
def db():
    STATE.mkdir(exist_ok=True)
    c=sqlite3.connect(STATE/"routing.sqlite3")
    c.execute("CREATE TABLE IF NOT EXISTS routes(role TEXT PRIMARY KEY,provider TEXT,model TEXT,inp REAL,out REAL,context INTEGER)")
    return c
def route(role):
    with db() as c:
        return c.execute("SELECT provider,model,inp,out,context FROM routes WHERE role=?",(role,)).fetchone()
def install(app):
    from fastapi import HTTPException
    @app.get("/api/settings/routes")
    def routes():
        with db() as c: return {"routes":c.execute("SELECT * FROM routes").fetchall(),"roles":ROLES}
    @app.post("/api/settings/routes")
    def save(body:Assignment):
        if body.role not in ROLES or body.provider not in PROVIDERS or not all(math.isfinite(x) and 0<x<=10000 for x in (body.input_price,body.output_price)):
            raise HTTPException(400,"Invalid route or pricing")
        with db() as c:
            c.execute("INSERT OR REPLACE INTO routes VALUES (?,?,?,?,?,?)",(body.role,body.provider,body.model,body.input_price,body.output_price,body.context))
        return {"ok":True}
    @app.delete("/api/settings/routes/{role}")
    def remove(role:str):
        with db() as c: c.execute("DELETE FROM routes WHERE role=?",(role,))
        return {"ok":True}
    @app.get("/api/settings/usage")
    def usage():
        path=STATE/"provider_usage.sqlite3"
        if not path.exists(): return {"usage":[]}
        with sqlite3.connect(path) as c:
            if not c.execute("SELECT 1 FROM sqlite_master WHERE name='usage'").fetchone(): return {"usage":[]}
            return {"usage":c.execute("SELECT at,provider,model,input_tokens,output_tokens,reserved FROM usage ORDER BY rowid DESC LIMIT 100").fetchall()}
