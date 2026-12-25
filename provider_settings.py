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
    persist: bool = False

def vault():
    import sys
    if sys.platform!="win32": raise ValueError("Windows Credential Manager required")
    from keyring.backends.Windows import WinVaultKeyring
    return WinVaultKeyring()

def install(app):
    @app.get("/api/settings/providers")
    def status():
        return {"providers":[{"id":p,"configured":bool(get_credential(p))} for p in PROVIDERS],"storage":"session or Windows vault"}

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
        if body.persist:
            try:
                import json
                vault().set_password("Artixcode Agent",body.provider,json.dumps([key,body.account_id if body.provider=="cloudflare" else ""]))
            except Exception:
                raise HTTPException(400,"Windows credential storage unavailable")
        with _lock:
            _credentials[body.provider]=(key,body.account_id if body.provider=="cloudflare" else "")
        return {"ok":True}

    @app.delete("/api/settings/providers/{provider}")
    def remove(provider: str):
        if provider not in PROVIDERS: raise HTTPException(400,"Unsupported provider")
        try:
            v=vault()
            if v.get_password("Artixcode Agent",provider) is not None:
                v.delete_password("Artixcode Agent",provider)
        except Exception:
            import sys
            if sys.platform=="win32": raise HTTPException(400,"Credential removal failed")
        with _lock: _credentials.pop(provider,None)
        return {"ok":True}

def get_credential(provider):
    with _lock: value=_credentials.get(provider)
    if value: return value
    try:
        import json
        raw=vault().get_password("Artixcode Agent",provider)
        if raw: return tuple(json.loads(raw))
    except Exception: pass
    return None
