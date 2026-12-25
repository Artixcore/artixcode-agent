"""Explicit priced inference for configured providers. No implicit retries/fallback."""
import json, math, sqlite3, datetime
from contextlib import closing
import requests
from universal_gateway import connection
from artixcode_agent import reserve, STATE, SECRET

def infer(provider, model, messages, pricing, approve, daily=500000, monthly=5000000, on_delta=None):
    # Pricing is operator-supplied microUSD per token, not live provider pricing.
    if not 0<daily<=500000 or not 0<monthly<=15000000:
        raise ValueError("Invalid budget")
    if not isinstance(model,str) or not model or len(model)>200 or any(c.isspace() for c in model):
        raise ValueError("Invalid model")
    if provider=="cloudflare" and not model.startswith("@cf/"):
        raise ValueError("Invalid Cloudflare model")
    if not isinstance(messages,list) or not messages or any(not isinstance(m,dict) or m.get("role") not in ("user","assistant","system") or not isinstance(m.get("content"),str) or SECRET.search(m["content"]) for m in messages):
        raise ValueError("Invalid or sensitive messages")
    payload=json.dumps(messages,ensure_ascii=False)
    if len(payload.encode())>24000: raise ValueError("Context limit")
    inp,out,context=pricing
    if not all(isinstance(x,(int,float)) and math.isfinite(x) and x>0 for x in (inp,out,context)) or not 4096<=context<=2000000:
        raise ValueError("Explicit positive pricing and context required")
    if len(payload.encode())+2048+1024>context: raise ValueError("Conservative context guard")
    base,headers=connection(provider)
    amount=math.ceil(context*inp+2048*out)
    if not approve(f"Send messages to {provider}/{model}; estimated reservation USD {amount/1e6:.6f}?"): return None
    reserve(amount,daily,monthly)
    body={"model":model,"messages":messages,"max_tokens":2048}
    url=base+"/chat/completions"
    if provider=="anthropic":
        body["system"]="\n".join(m["content"] for m in messages if m["role"]=="system")
        body["messages"]=[m for m in messages if m["role"]!="system"]
        url=base+"/messages"
    elif provider=="cloudflare":
        import re
        if not re.fullmatch(r"@cf/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",model): raise ValueError("Invalid model path")
        url=base+"/run/"+model
        body.pop("model")
    streaming=on_delta is not None and provider=="openai"
    if streaming:
        body.update(stream=True,stream_options={"include_usage":True})
    with requests.post(url,headers=headers,json=body,timeout=120,allow_redirects=False,**({"stream":True} if streaming else {})) as r:
        if r.status_code!=200: raise ValueError("Provider inference failed")
        if streaming:
            chunks=[]
            usage={}
            done=False
            size=0
            for line in r.iter_lines():
                if not line.startswith(b"data:"): continue
                raw=line[5:].strip()
                if raw==b"[DONE]":
                    done=True
                    break
                event=json.loads(raw)
                if event.get("error"): raise ValueError("Provider stream error")
                if event.get("usage"): usage=event["usage"]
                for choice in event.get("choices",[]):
                    delta=choice.get("delta",{}).get("content")
                    if isinstance(delta,str):
                        size+=len(delta)
                        if size>30000: raise ValueError("Response limit")
                        chunks.append(delta)
                        on_delta(delta)
            if not done: raise ValueError("Incomplete provider stream")
            data={"choices":[{"message":{"content":"".join(chunks)}}],"usage":usage}
        else:
            data=r.json()
    if provider=="anthropic":
        answer="".join(x.get("text","") for x in data["content"] if x.get("type")=="text")
        usage=data.get("usage",{})
    elif provider=="cloudflare":
        if not data.get("success"): raise ValueError("Cloudflare inference failed")
        answer=data["result"]["response"]
        usage=data["result"].get("usage",{})
    else:
        answer=data["choices"][0]["message"]["content"]
        usage=data.get("usage",{})
    input_tokens=usage.get("input_tokens",usage.get("prompt_tokens"))
    output_tokens=usage.get("output_tokens",usage.get("completion_tokens"))
    def count(v): return v if type(v) is int and v>=0 else None
    input_tokens,output_tokens=count(input_tokens),count(output_tokens)
    STATE.mkdir(exist_ok=True)
    with closing(sqlite3.connect(STATE/"provider_usage.sqlite3")) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS usage(at TEXT,provider TEXT,model TEXT,input_tokens INTEGER,output_tokens INTEGER,reserved INTEGER)")
        db.execute("INSERT INTO usage VALUES (?,?,?,?,?,?)",(datetime.datetime.now(datetime.timezone.utc).isoformat(),provider,model,input_tokens,output_tokens,amount))
    return {"answer":answer,"input_tokens":input_tokens,"output_tokens":output_tokens,"reserved_microUSD":amount}
