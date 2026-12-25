"""Explicit provider adapters. No automatic fallback or unpriced inference."""
import requests
from provider_settings import get_credential

ENDPOINTS={
 "openai":"https://api.openai.com/v1",
 "qwen":"https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
 "deepseek":"https://api.deepseek.com/v1",
 "gemini":"https://generativelanguage.googleapis.com/v1beta/openai",
 "mistral":"https://api.mistral.ai/v1",
 "groq":"https://api.groq.com/openai/v1",
 "openrouter":"https://openrouter.ai/api/v1",
 "anthropic":"https://api.anthropic.com/v1",
}
def connection(provider):
    credential=get_credential(provider)
    if not credential: raise ValueError("Configure provider first")
    key,account=credential
    if provider=="cloudflare":
        return "https://api.cloudflare.com/client/v4/accounts/"+account+"/ai",{"Authorization":"Bearer "+key}
    if provider=="anthropic":
        return ENDPOINTS[provider],{"x-api-key":key,"anthropic-version":"2023-06-01"}
    if provider not in ENDPOINTS: raise ValueError("Unsupported provider")
    return ENDPOINTS[provider],{"Authorization":"Bearer "+key}

def discover(provider):
    base,headers=connection(provider)
    url=base+("/models/search" if provider=="cloudflare" else "/models")
    with requests.get(url,headers=headers,timeout=20,allow_redirects=False) as response:
        if response.status_code!=200: raise ValueError("Provider rejected model discovery")
        data=response.json()
    entries=data.get("result" if provider=="cloudflare" else "data",[])
    if not isinstance(entries,list): raise ValueError("Unexpected provider response")
    return sorted({str(e.get("name" if provider=="cloudflare" else "id")) for e in entries if isinstance(e,dict) and e.get("name" if provider=="cloudflare" else "id")})[:500]

def install(app):
    from fastapi import HTTPException
    @app.post("/api/settings/providers/{provider}/models")
    def models(provider:str):
        try: return {"models":discover(provider)}
        except (ValueError,requests.RequestException,KeyError):
            raise HTTPException(400,"Model discovery failed; check credentials and provider availability")
