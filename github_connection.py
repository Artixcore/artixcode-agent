"""Local GitHub connection; read-only discovery, no Git credentials in URLs."""
import sys
import threading
import requests
from fastapi import HTTPException
from pydantic import BaseModel, Field
from provider_settings import vault

SERVICE = "Artixcode Studio GitHub"
_lock = threading.RLock()
_token = None

class Connect(BaseModel):
    token: str = Field(min_length=1, max_length=4096)
    persist: bool = False

def stored():
    if sys.platform != "win32":
        return None
    try:
        return vault().get_password(SERVICE, "github")
    except Exception:
        return None

def credential():
    with _lock:
        return _token or stored()

def github(path, token, params=None):
    try:
        with requests.get("https://api.github.com" + path, headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }, params=params, timeout=20, allow_redirects=False) as response:
            if response.status_code != 200:
                raise HTTPException(400, "GitHub request rejected (" + str(response.status_code) + ")")
            return response.json()
    except (requests.RequestException, ValueError):
        raise HTTPException(502, "GitHub connection failed")

def install(app):
    @app.get("/api/github/status")
    def status():
        token = credential()
        if not token:
            return {"connected": False}
        user = github("/user", token)
        return {"connected": True, "login": user["login"]}

    @app.post("/api/github/connect")
    def connect(body: Connect):
        global _token
        token = body.token.strip()
        if not token or any(c.isspace() for c in token):
            raise HTTPException(400, "Invalid token")
        user = github("/user", token)
        with _lock:
            try:
                if body.persist:
                    vault().set_password(SERVICE, "github", token)
                elif stored():
                    vault().delete_password(SERVICE, "github")
            except Exception:
                raise HTTPException(400, "Credential storage operation failed")
            _token = token
        return {"connected": True, "login": user["login"]}

    @app.delete("/api/github/connection")
    def disconnect():
        global _token
        with _lock:
            if sys.platform == "win32":
                try:
                    v = vault()
                    if v.get_password(SERVICE, "github") is not None:
                        v.delete_password(SERVICE, "github")
                except Exception:
                    raise HTTPException(400, "Credential removal failed")
            _token = None
        return {"connected": False}

    @app.get("/api/github/repos")
    def repositories(page: int = 1):
        if not 1 <= page <= 100:
            raise HTTPException(400, "Invalid page")
        token = credential()
        if not token:
            raise HTTPException(400, "Connect GitHub first")
        rows = github("/user/repos", token, {"per_page": 50, "page": page, "sort": "updated", "affiliation": "owner,collaborator,organization_member"})
        return {"repos": [{"name": r["full_name"], "private": r["private"], "branch": r["default_branch"], "archived": r["archived"]} for r in rows], "has_more": len(rows) == 50}
