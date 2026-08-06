"""Web demo: domain in -> live agent trace + pre-call brief out."""
import logging

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse

from app import config
from app.agent import research
from app.ratelimit import RateLimited, check, client_id_from

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="account-research-agent", version="1.0.0")


@app.get("/health")
def health():
    return {"status": "ok", "mock": config.MOCK}


@app.post("/research")
def research_endpoint(payload: dict, request: Request,
                      x_webhook_secret: str = Header(default="")):
    if config.WEBHOOK_SECRET and x_webhook_secret != config.WEBHOOK_SECRET:
        raise HTTPException(status_code=401, detail="invalid access key")
    try:
        # an agent run is up to 8 tool calls plus several model round-trips
        check(client_id_from(request))
    except RateLimited as limited:
        raise HTTPException(status_code=429, detail=str(limited),
                            headers={"Retry-After": str(limited.retry_after)})
    domain = (payload.get("domain") or "").strip().lower()
    domain = domain.removeprefix("https://").removeprefix("http://").split("/")[0]
    if "." not in domain:
        raise HTTPException(status_code=422, detail="valid domain required")
    return research(domain)


PAGE = """<!doctype html>
<html><head><title>Account Research Agent — live demo</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
 :root{--ink:#16232e;--mut:#5c6b78;--line:#dde4ea;--brand:#1f4e5f;--bad:#b3392e}
 *{box-sizing:border-box}
 body{font-family:system-ui,sans-serif;background:#f2f5f7;color:var(--ink);margin:0;
      padding:2.5rem 1rem;display:flex;flex-direction:column;align-items:center;gap:1.25rem}
 .card{background:#fff;border:1px solid var(--line);border-radius:12px;
       box-shadow:0 2px 10px rgba(22,35,46,.06);padding:1.75rem;width:100%;max-width:760px}
 h1{font-size:1.25rem;margin:0 0 .25rem}
 .sub{color:var(--mut);font-size:.85rem;margin:0 0 1rem}
 .row{display:flex;gap:.6rem}
 input{flex:1;padding:.7rem .8rem;border:1px solid var(--line);border-radius:8px;font:inherit}
 button{padding:.7rem 1.2rem;border:0;border-radius:8px;background:var(--brand);color:#fff;
        font:inherit;font-weight:600;cursor:pointer}
 button:disabled{opacity:.6;cursor:wait}
 .trace{font-size:.8rem;color:var(--mut);border-left:3px solid var(--line);
        padding-left:.8rem;margin:.9rem 0}
 .trace b{color:var(--brand)}
 .brief{line-height:1.55;font-size:.94rem}
 .brief h2{font-size:1rem;color:var(--brand);margin:1.1rem 0 .3rem}
 .brief ul{margin:.3rem 0;padding-left:1.2rem}
 .err{color:var(--bad);font-weight:600}
</style></head><body>
<div class="card">
 <h1>Account Research Agent</h1>
 <p class="sub">A raw tool-calling agent (no frameworks): give it a company domain and it
 decides which tools to use — CRM lookup (read-only key), vendor enrichment with cached
 credits, public-page analysis — then writes an AE-ready pre-call brief. Takes ~30–60s.</p>
 <div class="row">
  <input id="d" placeholder="acme.com" value="stripe.com">
  <button id="go">Research</button>
 </div>
</div>
<div class="card" id="result" style="display:none"></div>
<script>
/* Access key handling.
   Accept ?key=... once, remember it in localStorage, then strip it from the
   URL so a live access key never sits in the address bar during a screen
   share. Every later visit reads it from storage, so refreshing or typing
   the bare domain keeps working. */
const KEY_STORE='gtm_demo_key';
(function(){
  const p=new URLSearchParams(location.search).get('key');
  if(p){localStorage.setItem(KEY_STORE,p);history.replaceState({},'',location.pathname);}
})();
function demoKey(){return localStorage.getItem(KEY_STORE)||'';}
function promptForKey(){
  const k=prompt('Demo access key (stored in this browser only):','');
  if(k){localStorage.setItem(KEY_STORE,k.trim());location.reload();}
}
function keyBanner(){
  if(demoKey())return;
  const b=document.createElement('div');
  b.style.cssText='background:#fff6e5;border:1px solid #f0c775;border-radius:10px;'+
    'padding:.9rem 1.1rem;max-width:880px;width:100%;font-size:.88rem;color:#6b4e00';
  b.innerHTML='This demo is access-key gated so strangers cannot spend its vendor credits. '+
    '<button style="margin-left:.6rem;padding:.35rem .8rem;border:0;border-radius:6px;'+
    'background:#1f4e5f;color:#fff;font:inherit;font-weight:600;cursor:pointer" '+
    'onclick="promptForKey()">Enter key</button>';
  document.body.insertBefore(b,document.body.firstChild);
}
document.addEventListener('DOMContentLoaded',keyBanner);
const out=document.getElementById('result'),btn=document.getElementById('go');
function md(t){
 return t.replace(/^## (.*)$/gm,'<h2>$1</h2>').replace(/^- (.*)$/gm,'<li>$1</li>')
  .replace(/(<li>.*<\\/li>\\n?)+/g,m=>'<ul>'+m+'</ul>')
  .replace(/\\*\\*(.+?)\\*\\*/g,'<b>$1</b>').replace(/\\n\\n/g,'<p>');
}
btn.onclick=async()=>{
 const domain=document.getElementById('d').value.trim();
 btn.disabled=true;btn.textContent='Researching…';
 out.style.display='block';
 out.innerHTML='<p class="sub">Agent is choosing tools: CRM → enrichment → public pages…</p>';
 try{
  const key=demoKey();
  const res=await fetch('/research',{method:'POST',
   headers:{'Content-Type':'application/json','X-Webhook-Secret':key},
   body:JSON.stringify({domain})});
  const d=await res.json();
  if(!res.ok){out.innerHTML='<p class="err">'+(res.status===401?'Access key missing or invalid.':JSON.stringify(d.detail))+'</p>';}
  else{
   out.innerHTML='<h1>'+d.domain+'</h1>'+
    '<div class="trace">'+d.trace.map(t=>'<div><b>'+t.n+'. '+t.tool+'</b> '+JSON.stringify(t.input)+'</div>').join('')+
    '<div>→ '+d.tool_calls+' tool calls</div></div>'+
    '<div class="brief">'+md(d.brief)+'</div>';
  }
 }catch(e){out.innerHTML='<p class="err">'+e+'</p>';}
 btn.disabled=false;btn.textContent='Research';
};
</script></body></html>"""


@app.get("/", response_class=HTMLResponse)
def page():
    return PAGE


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8004)
