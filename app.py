"""Web chat app for the Student Records Assistant.  Run: python app.py"""
import os
import uuid

from flask import Flask, jsonify, request

import agent
import records

app = Flask(__name__)
SESSIONS = {}  # session id -> message history (in memory)

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Student Records Assistant</title>
<style>
:root{--navy:#0a1931;--teal:#0e8f82;--line:#cbd5e1;--bg:#f4f7fb}
*{box-sizing:border-box}body{margin:0;font-family:Arial,Helvetica,sans-serif;background:var(--bg);color:var(--navy)}
header{background:var(--navy);color:#fff;padding:14px 20px;border-bottom:4px solid #17c3b2}
header h1{margin:0;font-size:20px}header small{color:#b8c4d6}
main{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:16px;padding:16px;max-width:1200px;margin:auto}
@media(max-width:850px){main{grid-template-columns:1fr}}
.card{background:#fff;border:1px solid var(--line);border-radius:10px;padding:14px}
h2{font-size:15px;margin:0 0 10px;color:var(--teal)}
#log{height:420px;overflow:auto;border:1px solid var(--line);border-radius:8px;padding:10px;background:#fbfdff}
.msg{margin:8px 0;padding:8px 12px;border-radius:10px;max-width:92%;white-space:pre-wrap;line-height:1.4}
.me{background:#dff5f2;margin-left:auto}.bot{background:#eef1f8}
form{display:flex;gap:8px;margin-top:10px}input[type=text]{flex:1;padding:10px;border:1px solid var(--line);border-radius:8px;font-size:15px}
button{background:var(--teal);color:#fff;border:0;border-radius:8px;padding:9px 14px;font-size:14px;cursor:pointer}
button.ghost{background:#fff;color:var(--navy);border:1px solid var(--line);padding:4px 9px;font-size:12px}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
table{width:100%;border-collapse:collapse;font-size:12.5px}th,td{text-align:left;padding:5px 6px;border-bottom:1px solid var(--line)}
.name{display:flex;gap:8px;align-items:center;margin-bottom:8px;font-size:13px}.name input{padding:6px;border:1px solid var(--line);border-radius:6px}
.empty{color:#64748b;font-size:13px}
</style></head><body>
<header><h1>Student Records Assistant</h1><small>Marks · Attendance · Class details · Placement · Internship</small></header>
<main>
<section class="card">
  <div class="name">Your name: <input id="who" placeholder="for the change log"></div>
  <div id="log"></div>
  <div class="chips" id="chips"></div>
  <form id="f"><input type="text" id="q" placeholder="e.g. Set CAT1 mark of 731123106101 to 45" autocomplete="off"><button>Send</button></form>
</section>
<section>
  <div class="card" id="pendingCard" style="display:none"><h2>Waiting for approval</h2><div id="pending"></div></div>
  <div class="card" style="margin-top:16px"><h2>Recent changes</h2><div id="audit"></div></div>
</section>
</main>
<script>
const $=id=>document.getElementById(id);
const who=()=>($('who').value.trim()||'anonymous');
$('who').value=localStorage.getItem('who')||'';$('who').oninput=()=>localStorage.setItem('who',$('who').value);
function add(cls,text){const d=document.createElement('div');d.className='msg '+cls;d.textContent=text;$('log').appendChild(d);$('log').scrollTop=1e9;return d}
add('bot','Hi! Tell me which student and what to update. I can change marks, attendance, class details, contact info, fees, placement and internship records.');
['Show record of 731123106102','Set attendance of 731123106104 to 78','Mark 731123106102 as placed at Example Tech with 4.2 LPA','List students of ECE year 4 section A'].forEach(t=>{
  const b=document.createElement('button');b.className='ghost';b.textContent=t;b.onclick=()=>{$('q').value=t;$('q').focus()};$('chips').appendChild(b)});
async function api(url,body){const r=await fetch(url,{method:body?'POST':'GET',headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});return r.json()}
$('f').onsubmit=async e=>{e.preventDefault();const t=$('q').value.trim();if(!t)return;$('q').value='';add('me',t);const w=add('bot','…');
  try{const r=await api('/api/chat',{message:t,user:who()});w.textContent=r.reply||r.error}catch(x){w.textContent='Could not reach the server.'}refresh()};
function cell(t){const td=document.createElement('td');td.textContent=t;return td}
async function refresh(){
  const p=await api('/api/pending');$('pendingCard').style.display=p.length?'block':'none';
  const pd=$('pending');pd.textContent='';
  if(p.length){const t=document.createElement('table');p.forEach(c=>{const tr=document.createElement('tr');
    [c.name,c.field,c.old+' → '+c.new].forEach(x=>tr.appendChild(cell(x)));
    const td=document.createElement('td');
    const a=document.createElement('button');a.className='ghost';a.textContent='Approve';a.onclick=async()=>{await api('/api/approve',{ids:[c.id],user:who()});refresh()};
    const r=document.createElement('button');r.className='ghost';r.textContent='Reject';r.onclick=async()=>{await api('/api/reject',{ids:[c.id]});refresh()};
    td.append(a,' ',r);tr.appendChild(td);t.appendChild(tr)});pd.appendChild(t)}
  const a=await api('/api/audit');const ad=$('audit');ad.textContent='';
  if(!a.length){ad.innerHTML='<div class="empty">No changes yet.</div>';return}
  const t=document.createElement('table');
  const h=document.createElement('tr');['Time','Student','Field','Change','By',''].forEach(x=>{const th=document.createElement('th');th.textContent=x;h.appendChild(th)});t.appendChild(h);
  a.forEach(c=>{const tr=document.createElement('tr');
    [c.Timestamp.slice(5,16),c.Name,c.Field,c.OldValue+' → '+c.NewValue,c.ApprovedBy].forEach(x=>tr.appendChild(cell(x)));
    const td=document.createElement('td');
    if(!String(c.Reason).startsWith('UNDO')){const u=document.createElement('button');u.className='ghost';u.textContent='Undo';
      u.onclick=async()=>{const r=await api('/api/undo',{row:c.Row,user:who()});if(r.error)alert(r.error);refresh()};td.appendChild(u)}
    tr.appendChild(td);t.appendChild(tr)});ad.appendChild(t)}
refresh();
</script></body></html>"""


@app.get("/")
def index():
    return PAGE


@app.post("/api/chat")
def chat():
    data = request.get_json(force=True)
    msg = (data.get("message") or "").strip()[:2000]
    if not msg:
        return jsonify(error="Empty message"), 400
    sid = request.cookies.get("sid") or uuid.uuid4().hex
    history = SESSIONS.setdefault(sid, [])
    if len(history) > 60:  # keep context bounded
        del history[:-40]
        while history and not (history[0]["role"] == "user" and isinstance(history[0]["content"], str)):
            history.pop(0)
    try:
        reply = agent.run_turn(history, msg, user=(data.get("user") or "anonymous")[:40])
    except Exception as e:  # missing API key, network, etc.
        return jsonify(reply=f"Sorry, the assistant could not respond ({type(e).__name__}: {e})")
    resp = jsonify(reply=reply)
    resp.set_cookie("sid", sid, httponly=True, samesite="Lax")
    return resp


@app.get("/api/pending")
def pending():
    return jsonify(records.list_pending())


@app.post("/api/approve")
def approve():
    d = request.get_json(force=True)
    return jsonify(records.apply_changes(d.get("ids", []), approved_by=(d.get("user") or "anonymous")[:40]))


@app.post("/api/reject")
def reject():
    records.reject_changes(request.get_json(force=True).get("ids", []))
    return jsonify(ok=True)


@app.get("/api/audit")
def audit():
    return jsonify(records.recent_audit(20))


@app.post("/api/undo")
def do_undo():
    d = request.get_json(force=True)
    try:
        return jsonify(records.undo(d.get("row"), by=(d.get("user") or "anonymous")[:40]))
    except (ValueError, TypeError, IndexError) as e:
        return jsonify(error=str(e)), 400


if __name__ == "__main__":
    records.seed()
    host = os.environ.get("HOST", "0.0.0.0")  # reachable by others on the same network
    app.run(host=host, port=int(os.environ.get("PORT", "5000")))
