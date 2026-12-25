"""Session-only provider credentials. Never persisted or returned to browser."""
import threading
from pydantic import BaseModel, Field
from fastapi import HTTPException

PROVIDERS = ("openai","qwen","anthropic","cloudflare","deepseek","gemini","mistral","groq","openrouter")
_lock=threading.Lock()
_credentials={}

class Credential(BaseModel):
    provider: str
    api_key: str = Field(default="",max_length=4096)
    account_id: str = Field(default="",max_length=128)

def install(app):
    @app.get("/api/settings/providers")
    def status():
        with _lock:
            return {"providers":[{"id":p,"configured":p in _credentials} for p in PROVIDERS],"storage":"session-only"}

    @app.post("/api/settings/providers")
    def save(body: Credential):
        import re
        if body.provider not in PROVIDERS:
            raise HTTPException(400,"Unsupported provider")
        key=body.api_key.strip()
        if not key or any(c.isspace() for c in key):
            raise HTTPException(400,"Invalid API key")
        if body.provider=="cloudflare" and not re.fullmatch(r"[a-fA-F0-9]{32}",body.account_id):
            raise HTTPException(400,"Cloudflare account ID required")
        with _lock:
            _credentials[body.provider]=(key,body.account_id if body.provider=="cloudflare" else "")
        return {"ok":True}

    @app.delete("/api/settings/providers/{provider}")
    def remove(provider: str):
        if provider not in PROVIDERS: raise HTTPException(400,"Unsupported provider")
        with _lock: _credentials.pop(provider,None)
        return {"ok":True}

def get_credential(provider):
    with _lock: return _credentials.get(provider)
