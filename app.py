import os
import sys
import json
import time
import threading
import subprocess
import requests
from flask import Flask, render_template_string, request, jsonify

app = Flask(__name__)

CONFIG_FILE = os.environ.get("CONFIG_FILE", "lewis_host.json")
KEEPALIVE_URL = os.environ.get("KEEPALIVE_URL", "")
KEEPALIVE_INTERVAL = int(os.environ.get("KEEPALIVE_INTERVAL", "600"))
BOT_FILE = os.environ.get("BOT_FILE", "monster_runtime.py")

BOT_CODE = r'''
import os
import re
import json
import time
import threading
import requests
import websocket

USER_NAME = os.environ.get("LEWIS_BOT_NAME", "𝐋ᴇᴡɪs")
OWNER_ID = os.environ.get("LEWIS_OWNER_ID", "").strip()
TOKEN = os.environ.get("LEWIS_BOT_TOKEN", "").strip()
PREFIX = "!"

RUNNING = {}
RUNNING_LOCK = threading.Lock()
MY_ID = None
MY_NAME = ""

BOLD = {'A':'𝐀','B':'𝐁','C':'𝐂','D':'𝐃','E':'𝐄','F':'𝐅','G':'𝐆','H':'𝐇','I':'𝐈','J':'𝐉','K':'𝐊','L':'𝐋','M':'𝐌','N':'𝐍','O':'𝐎','P':'𝐏','Q':'𝐐','R':'𝐑','S':'𝐒','T':'𝐓','U':'𝐔','V':'𝐕','W':'𝐖','X':'𝐗','Y':'𝐘','Z':'𝐙','a':'𝐚','b':'𝐛','c':'𝐜','d':'𝐝','e':'𝐞','f':'𝐟','g':'𝐠','h':'𝐡','i':'𝐢','j':'𝐣','k':'𝐤','l':'𝐥','m':'𝐦','n':'𝐧','o':'𝐨','p':'𝐩','q':'𝐪','r':'𝐫','s':'𝐬','t':'𝐭','u':'𝐮','v':'𝐯','w':'𝐰','x':'𝐱','y':'𝐲','z':'𝐳','0':'𝟎','1':'𝟏','2':'𝟐','3':'𝟑','4':'𝟒','5':'𝟓','6':'𝟔','7':'𝟕','8':'𝟖','9':'𝟗'}

MOONS = ["🌑","🌒","🌓","🌔","🌕","🌖","🌗","🌘"]

def bold(t):
    return ''.join(BOLD.get(c, c) for c in t)

def send(cid, text):
    try:
        requests.post(
            f"https://discord.com/api/v9/channels/{cid}/messages",
            headers={"Authorization": TOKEN, "Content-Type": "application/json"},
            json={"content": text[:1990]},
            timeout=8,
        )
    except Exception as e:
        print(f"[!] send err: {e}")

def rename(cid, name):
    try:
        r = requests.patch(
            f"https://discord.com/api/v9/channels/{cid}",
            headers={"Authorization": TOKEN, "Content-Type": "application/json"},
            json={"name": name[:100]},
            timeout=8,
        )
        return r.status_code == 200
    except Exception:
        return False

def gcnc_loop(cid, base_text):
    key = str(cid)
    while RUNNING.get(key):
        moon = MOONS[int(time.time() * 5) % len(MOONS)]
        name = f"{bold(base_text)} {moon} {bold(USER_NAME)}"
        ok = rename(cid, name)
        time.sleep(0.05 if ok else 0.5)
    RUNNING.pop(key, None)
    print(f"[+] gcnc stopped in {cid}")

def start_gcnc(cid, text):
    key = str(cid)
    with RUNNING_LOCK:
        if RUNNING.get(key):
            send(cid, "⚠️ gcnc already running in this channel.")
            return
        RUNNING[key] = True
    send(cid, f"🔁 gcnc started · base: `{text}`")
    threading.Thread(target=gcnc_loop, args=(cid, text), daemon=True).start()

def stop_gcnc(cid):
    key = str(cid)
    with RUNNING_LOCK:
        if key in RUNNING:
            RUNNING[key] = False
            send(cid, "🛑 gcnc stopped.")
        else:
            send(cid, "ℹ️ No gcnc running here.")

def handle_command(cid, content):
    global OWNER_ID
    parts = content[len(PREFIX):].strip().split(maxsplit=1)
    if not parts:
        return
    cmd = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""

    if cmd == "gcnc":
        if not arg:
            send(cid, "usage: `!gcnc <text>`")
            return
        start_gcnc(cid, arg)
        return

    if cmd in ("stopgcnc", "stopnc"):
        stop_gcnc(cid)
        return

    if cmd == "ping":
        send(cid, f"🏓 pong · running: {sum(1 for v in RUNNING.values() if v)}")
        return

    if cmd == "help":
        send(cid, "**𝐋ᴇᴡɪs commands**\n`!gcnc <text>` — start rename loop\n`!stopgcnc` — stop\n`!ping` — check\n`!help` — this")
        return

def on_message(ws, raw):
    global MY_ID, MY_NAME
    try:
        data = json.loads(raw)
    except Exception:
        return
    op = data.get("op")
    if op == 10:
        hb = data["d"]["heartbeat_interval"] / 1000.0
        def heartbeat():
            while True:
                try:
                    ws.send(json.dumps({"op": 1, "d": None}))
                except Exception:
                    break
                time.sleep(hb)
        threading.Thread(target=heartbeat, daemon=True).start()
        ws.send(json.dumps({"op": 2, "d": {
            "token": TOKEN,
            "properties": {"os": "linux", "browser": "chrome", "device": "pc"},
            "presence": {"status": "online", "since": 0,
                         "activities": [{"name": f"{USER_NAME} 🪽", "type": 0}], "afk": False}
        }}))
        try:
            r = requests.get("https://discord.com/api/v9/users/@me",
                             headers={"Authorization": TOKEN}, timeout=8)
            if r.status_code == 200:
                d = r.json()
                MY_ID = d.get("id")
                MY_NAME = d.get("username", "")
                print(f"[+] connected as {MY_NAME} ({MY_ID})")
                if not OWNER_ID and MY_ID:
                    OWNER_ID = MY_ID
        except Exception as e:
            print(f"[!] me fetch err: {e}")
        return
    if data.get("t") != "MESSAGE_CREATE":
        return
    msg = data.get("d", {})
    author = msg.get("author", {}) or {}
    if author.get("id") == MY_ID or author.get("bot"):
        return
    if OWNER_ID and str(author.get("id")) != str(OWNER_ID):
        return
    content = (msg.get("content") or "").strip()
    if not content.startswith(PREFIX):
        return
    cid = msg.get("channel_id")
    if not cid:
        return
    handle_command(cid, content)

def run():
    if not TOKEN:
        print("[!] LEWIS_BOT_TOKEN missing — cannot start")
        return
    while True:
        try:
            print("[~] connecting gateway")
            ws = websocket.WebSocketApp(
                "wss://gateway.discord.gg/?v=9&encoding=json",
                on_message=on_message,
            )
            ws.run_forever()
        except Exception as e:
            print(f"[!] ws err: {e}")
        time.sleep(5)

if __name__ == "__main__":
    run()
'''

INDEX_HTML = r'''
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>𝐋ᴇ𝐖ɪꜱ 𝐊ᴇɴɢ 𝐌ᴇɴ𝐔</title>
<style>
:root{--bg:#16130f;--panel:#221d16;--panel2:#2a2419;--ink:#efe4cf;--dim:#9a8f7e;--accent:#c9663d;--accent2:#7a9e5d;--line:#3a3227;--bad:#b34a3a}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--ink);font-family:'Courier New',ui-monospace,monospace;font-size:13px;line-height:1.5;padding:28px 32px;min-height:100vh}
header{display:flex;justify-content:space-between;align-items:baseline;border-bottom:1px solid var(--line);padding-bottom:14px;margin-bottom:22px}
header h1{font-size:22px;letter-spacing:4px;color:var(--accent);font-weight:bold}
header .meta{color:var(--dim);font-size:11px;letter-spacing:1px}
header .meta span{margin-left:18px}
.toolbar{display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px;margin-bottom:22px}
.tool-card{background:var(--panel);border:1px solid var(--line);padding:14px 16px;display:flex;flex-direction:column;gap:8px}
.tool-card label{color:var(--dim);font-size:10px;letter-spacing:1.5px;text-transform:uppercase}
.tool-card input{background:#0e0b08;border:1px solid var(--line);color:var(--ink);padding:8px 10px;font-family:inherit;font-size:12px}
.tool-card button{background:var(--accent);border:none;color:#16130f;padding:8px;font-family:inherit;font-weight:bold;letter-spacing:1.5px;cursor:pointer;font-size:11px}
.tool-card button:hover{opacity:.9}
.tool-card .hint{color:var(--dim);font-size:10px;letter-spacing:.5px}
.bots-list{display:flex;flex-direction:column;gap:10px}
.bot{background:var(--panel);border:1px solid var(--line)}
.bot .head{display:flex;justify-content:space-between;align-items:center;padding:12px 16px;border-bottom:1px solid var(--line)}
.bot .name{font-weight:bold;letter-spacing:1.5px;color:var(--ink)}
.bot .name small{color:var(--dim);margin-left:8px;font-weight:normal;letter-spacing:0}
.bot .badge{font-size:10px;padding:3px 10px;border:1px solid var(--line);letter-spacing:1.5px;text-transform:uppercase}
.bot .badge.running{color:var(--accent2);border-color:var(--accent2)}
.bot .badge.stopped{color:var(--bad);border-color:var(--bad)}
.bot .body{padding:12px 16px;display:flex;justify-content:space-between;align-items:center;gap:14px}
.bot .info{color:var(--dim);font-size:11px;letter-spacing:.5px}
.bot .info b{color:var(--ink)}
.bot .actions{display:flex;gap:8px}
.bot .actions button{background:transparent;border:1px solid var(--line);color:var(--ink);padding:7px 16px;font-family:inherit;cursor:pointer;letter-spacing:1.5px;font-size:11px}
.bot .actions button:hover{border-color:var(--accent);color:var(--accent)}
.bot .actions button.stop:hover{border-color:var(--bad);color:var(--bad)}
.bot .actions button.del:hover{border-color:var(--bad);color:var(--bad)}
.empty{text-align:center;color:var(--dim);padding:44px;border:1px dashed var(--line);letter-spacing:1px}
.logs-panel{background:#0e0b08;border:1px solid var(--line);margin-top:20px;padding:12px 16px;max-height:280px;overflow-y:auto;font-size:11px;color:var(--dim);line-height:1.6}
.logs-panel .l{white-space:pre-wrap}
.logs-panel .l .ts{color:#6e6553;margin-right:8px}
.logs-panel .l.ok{color:var(--accent2)}
.logs-panel .l.err{color:var(--bad)}
.toast{position:fixed;bottom:24px;right:24px;background:var(--panel);border:1px solid var(--accent);color:var(--ink);padding:12px 20px;font-size:12px;letter-spacing:1px;opacity:0;transition:opacity .25s;pointer-events:none}
.toast.show{opacity:1}
.toast.err{border-color:var(--bad);color:var(--bad)}
</style>
</head>
<body>

<header>
  <h1>𝐋ᴇ𝐖ɪꜱ 𝐊ᴇɴɢ 𝐌ᴇɴ𝐔</h1>
  <div class="meta">
    <span id="stat">loading…</span>
  </div>
</header>

<div class="toolbar">
  <div class="tool-card">
    <label>Owner ID</label>
    <input id="owner-input" placeholder="discord user id (numeric)" value="{{ owner_id or '' }}">
    <button onclick="setOwner()">SET OWNER</button>
    <span class="hint">env · LEWIS_OWNER_ID</span>
  </div>

  <div class="tool-card">
    <label>Bot Token</label>
    <input id="token-input" placeholder="MTUz...">
    <button onclick="addToken()">+ ADD TOKEN</button>
    <span class="hint">env · LEWIS_BOT_TOKEN</span>
  </div>

  <div class="tool-card">
    <label>Bot Name</label>
    <input id="name-input" placeholder="lewis-01">
    <button onclick="refreshBots()">REFRESH</button>
    <span class="hint">env · LEWIS_BOT_NAME</span>
  </div>
</div>

<div class="bots-list" id="bots">
{% if bots %}
  {% for b in bots %}
  <div class="bot">
    <div class="head">
      <div class="name">{{ b.name }}<small>{{ b.masked }}</small></div>
      <div class="badge {{ 'running' if b.running else 'stopped' }}">{{ 'running' if b.running else 'stopped' }}</div>
    </div>
    <div class="body">
      <div class="info">ID · <b>{{ b.id }}</b> · user · <b>{{ b.username }}</b></div>
      <div class="actions">
        {% if not b.running %}
        <button onclick="startBot('{{ b.id }}')">START</button>
        {% else %}
        <button class="stop" onclick="stopBot('{{ b.id }}')">STOP</button>
        {% endif %}
        <button class="del" onclick="removeBot('{{ b.id }}')">REMOVE</button>
      </div>
    </div>
  </div>
  {% endfor %}
{% else %}
  <div class="empty">no bots yet · add a token above</div>
{% endif %}
</div>

<div class="logs-panel" id="logs">
<div class="l">[system] ready · waiting for events</div>
</div>

<div class="toast" id="toast"></div>

<script>
function toast(msg, err){
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.className = 'toast show' + (err ? ' err' : '');
  setTimeout(() => t.className = 'toast', 2400);
}

async function post(url, body){
  const r = await fetch(url, {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify(body || {})
  });
  return r.json();
}

async function setOwner(){
  const v = document.getElementById('owner-input').value.trim();
  if(!v){ toast('owner id empty', true); return; }
  const r = await post('/api/set_owner', {owner_id: v});
  toast(r.ok ? 'owner id saved' : (r.msg || 'failed'), !r.ok);
}

async function addToken(){
  const tok = document.getElementById('token-input').value.trim();
  const name = document.getElementById('name-input').value.trim() || 'lewis';
  if(!tok){ toast('token empty', true); return; }
  toast('validating...');
  const r = await post('/api/add_token', {token: tok, name: name});
  toast(r.ok ? ('added · ' + r.username) : (r.msg || 'invalid'), !r.ok);
  if(r.ok){
    document.getElementById('token-input').value = '';
    setTimeout(refreshBots, 400);
  }
}

async function startBot(id){
  toast('starting...');
  const r = await post('/api/start', {id: id});
  toast(r.ok ? 'started' : (r.msg || 'failed'), !r.ok);
  setTimeout(refreshBots, 600);
}

async function stopBot(id){
  const r = await post('/api/stop', {id: id});
  toast(r.ok ? 'stopped' : (r.msg || 'failed'), !r.ok);
  setTimeout(refreshBots, 500);
}

async function removeBot(id){
  if(!confirm('remove this bot?')) return;
  const r = await post('/api/remove_token', {id: id});
  toast(r.ok ? 'removed' : 'failed', !r.ok);
  setTimeout(refreshBots, 400);
}

function refreshBots(){ location.reload(); }

async function pollLogs(){
  try{
    const r = await fetch('/api/logs');
    const data = await r.json();
    const panel = document.getElementById('logs');
    let lines = [];
    for(const bid in data){
      for(const e of data[bid]){
        const m = e.m || '';
        const cls = (m.includes('[!]') || m.includes('[X]') || m.includes('Error') || m.includes('Traceback')) ? 'err'
                  : (m.includes('[+]') || m.includes('[OK]') || m.includes('connected')) ? 'ok' : '';
        lines.push('<div class="l ' + cls + '"><span class="ts">' + e.t + '</span>' + bid.slice(-4) + ' · ' + m + '</div>');
      }
    }
    if(lines.length){
      panel.innerHTML = lines.slice(-140).join('');
      panel.scrollTop = panel.scrollHeight;
    }
  }catch(e){}
}

async function pollStat(){
  try{
    const r = await fetch('/api/status');
    const d = await r.json();
    document.getElementById('stat').textContent = d.running + ' running · ' + d.total + ' total';
  }catch(e){}
}

setInterval(pollLogs, 3000);
setInterval(pollStat, 5000);
pollLogs();
pollStat();
</script>

</body>
</html>
'''

def _write_bot_file():
    try:
        with open(BOT_FILE, "w", encoding="utf-8") as f:
            f.write(BOT_CODE)
        return True
    except Exception as e:
        print(f"[!] failed writing bot file: {e}")
        return False

_write_bot_file()

PROCS = {}
LOGS = {}
LOG_LOCK = threading.Lock()

def _append_log(bid, line):
    with LOG_LOCK:
        LOGS.setdefault(bid, []).append({"t": time.strftime("%H:%M:%S"), "m": line})
        if len(LOGS[bid]) > 800:
            LOGS[bid] = LOGS[bid][-800:]

def _reader(bid, proc):
    try:
        for raw in iter(proc.stdout.readline, b""):
            try:
                line = raw.decode("utf-8", "ignore").rstrip()
            except Exception:
                line = str(raw)
            if line:
                _append_log(bid, line)
    except Exception as e:
        _append_log(bid, f"[!] reader died: {e}")

def load_cfg():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE) as f:
                return json.load(f)
        except Exception:
            return {"bots": [], "owner_id": ""}
    return {"bots": [], "owner_id": ""}

def save_cfg(cfg):
    try:
        with open(CONFIG_FILE, "w") as f:
            json.dump(cfg, f, indent=2)
        return True
    except Exception:
        return False

def validate_token(tok):
    try:
        r = requests.get("https://discord.com/api/v9/users/@me",
                         headers={"Authorization": tok}, timeout=8)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return None

def _spawn(bid, token, owner_id, name):
    if not os.path.exists(BOT_FILE):
        _write_bot_file()
    env = os.environ.copy()
    env["LEWIS_OWNER_ID"] = owner_id
    env["LEWIS_BOT_TOKEN"] = token
    env["LEWIS_BOT_NAME"] = name
    env["LEWIS_BOT_ID"] = bid
    env["PYTHONUNBUFFERED"] = "1"
    try:
        proc = subprocess.Popen(
            [sys.executable, "-u", BOT_FILE],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=env,
            bufsize=0,
        )
    except Exception as e:
        _append_log(bid, f"[!] spawn failed: {e}")
        return False
    PROCS[bid] = proc
    threading.Thread(target=_reader, args=(bid, proc), daemon=True).start()
    return True

def _keepalive():
    if not KEEPALIVE_URL:
        return
    while True:
        try:
            requests.get(KEEPALIVE_URL, timeout=10)
        except Exception:
            pass
        time.sleep(KEEPALIVE_INTERVAL)

threading.Thread(target=_keepalive, daemon=True).start()

@app.route("/")
def panel():
    cfg = load_cfg()
    bots_view = []
    for b in cfg.get("bots", []):
        bid = str(b.get("id"))
        proc = PROCS.get(bid)
        alive = proc is not None and proc.poll() is None
        tok = b.get("token", "")
        masked = (tok[:12] + "..." + tok[-6:]) if tok else ""
        bots_view.append({
            "id": bid,
            "name": b.get("name", "lewis"),
            "username": b.get("username", "?"),
            "masked": masked,
            "running": alive,
        })
    return render_template_string(INDEX_HTML,
                                  bots=bots_view,
                                  owner_id=cfg.get("owner_id", ""))

@app.route("/api/set_owner", methods=["POST"])
def api_set_owner():
    data = request.get_json() or {}
    oid = str(data.get("owner_id", "")).strip()
    if not oid.isdigit():
        return jsonify({"ok": False, "msg": "numeric id only"})
    cfg = load_cfg()
    cfg["owner_id"] = oid
    save_cfg(cfg)
    return jsonify({"ok": True})

@app.route("/api/add_token", methods=["POST"])
def api_add_token():
    data = request.get_json() or {}
    tok = str(data.get("token", "")).strip()
    name = str(data.get("name", "")).strip() or "lewis"
    if not tok:
        return jsonify({"ok": False, "msg": "token empty"})
    me = validate_token(tok)
    if not me:
        return jsonify({"ok": False, "msg": "invalid token"})
    cfg = load_cfg()
    for b in cfg.get("bots", []):
        if b.get("token") == tok:
            return jsonify({"ok": False, "msg": "already added"})
    bid = str(int(time.time() * 1000))
    cfg.setdefault("bots", []).append({
        "id": bid,
        "token": tok,
        "name": name,
        "username": me.get("username", "?"),
    })
    save_cfg(cfg)
    return jsonify({"ok": True, "id": bid, "username": me.get("username", "?")})

@app.route("/api/remove_token", methods=["POST"])
def api_remove():
    data = request.get_json() or {}
    bid = str(data.get("id", ""))
    proc = PROCS.get(bid)
    if proc and proc.poll() is None:
        try:
            proc.terminate()
        except Exception:
            pass
    PROCS.pop(bid, None)
    cfg = load_cfg()
    cfg["bots"] = [b for b in cfg.get("bots", []) if str(b.get("id")) != bid]
    save_cfg(cfg)
    return jsonify({"ok": True})

@app.route("/api/start", methods=["POST"])
def api_start():
    data = request.get_json() or {}
    bid = str(data.get("id", ""))
    cfg = load_cfg()
    bot = next((b for b in cfg.get("bots", []) if str(b.get("id")) == bid), None)
    if not bot:
        return jsonify({"ok": False, "msg": "bot not found"})
    if PROCS.get(bid) and PROCS[bid].poll() is None:
        return jsonify({"ok": False, "msg": "already running"})
    ok = _spawn(bid, bot["token"], cfg.get("owner_id", ""), bot.get("name", "lewis"))
    return jsonify({"ok": ok})

@app.route("/api/stop", methods=["POST"])
def api_stop():
    data = request.get_json() or {}
    bid = str(data.get("id", ""))
    proc = PROCS.get(bid)
    if proc and proc.poll() is None:
        try:
            proc.terminate()
        except Exception:
            pass
        return jsonify({"ok": True})
    return jsonify({"ok": False, "msg": "not running"})

@app.route("/api/logs")
def api_logs():
    with LOG_LOCK:
        return jsonify(LOGS)

@app.route("/api/status")
def api_status():
    cfg = load_cfg()
    running = sum(1 for p in PROCS.values() if p.poll() is None)
    return jsonify({
        "total": len(cfg.get("bots", [])),
        "running": running,
        "owner_id": cfg.get("owner_id", ""),
        "ts": int(time.time()),
    })

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, threaded=True)