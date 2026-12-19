"""TradeNotion - a Notion-style trading workspace in one Python file.
Run:  pip install flask  &&  python app.py   -> http://127.0.0.1:5000
Features: nested pages with markdown notes, a trade journal "database"
(add/edit/delete, filter by symbol/tag), auto P&L, dashboard stats + equity curve.
"""
import sqlite3, datetime
from flask import Flask, g, request, redirect, url_for, render_template_string, jsonify

DB = "tradenotion.db"
app = Flask(__name__)

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB); g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close(_):
    d = g.pop("db", None)
    if d: d.close()

def init():
    c = sqlite3.connect(DB)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS pages(id INTEGER PRIMARY KEY, parent_id INTEGER,
      title TEXT, icon TEXT DEFAULT '📄', body TEXT DEFAULT '', updated TEXT);
    CREATE TABLE IF NOT EXISTS trades(id INTEGER PRIMARY KEY, date TEXT, symbol TEXT,
      side TEXT, qty REAL, entry REAL, exit REAL, fees REAL DEFAULT 0,
      strategy TEXT, tags TEXT, notes TEXT);""")
    if not c.execute("SELECT 1 FROM pages").fetchone():
        now = datetime.datetime.now().isoformat(timespec="minutes")
        c.execute("INSERT INTO pages(title,icon,body,updated) VALUES(?,?,?,?)",
                  ("Trading Plan", "🎯", "# My Rules\n- Risk max 1% per trade\n- No trades first 15 min\n\n## Setups\n- Breakout\n- Pullback to 20 EMA", now))
    c.commit(); c.close()

def pnl(t):
    if t["exit"] is None or t["entry"] is None: return None
    d = (t["exit"] - t["entry"]) if t["side"] == "LONG" else (t["entry"] - t["exit"])
    return round(d * t["qty"] - (t["fees"] or 0), 2)

BASE = """<!doctype html><html><head><meta charset=utf-8><title>TradeNotion</title>
<script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<style>
body{margin:0;font-family:-apple-system,Segoe UI,sans-serif;display:flex;color:#37352f}
nav{width:240px;background:#f7f6f3;height:100vh;padding:14px;box-sizing:border-box;position:fixed;overflow:auto}
nav a{display:block;padding:5px 8px;border-radius:4px;color:#37352f;text-decoration:none;font-size:14px}
nav a:hover{background:#e9e8e4} nav h4{font-size:11px;color:#999;margin:16px 8px 4px}
main{margin-left:240px;padding:40px 80px;flex:1;max-width:1000px}
input,select,textarea{font:inherit;border:1px solid #ddd;border-radius:4px;padding:5px}
.title{font-size:38px;font-weight:700;border:none;width:100%;outline:none}
textarea.body{width:100%;min-height:300px;border:none;outline:none;font-family:monospace}
table{border-collapse:collapse;width:100%;font-size:14px} td,th{border:1px solid #eee;padding:6px;text-align:left}
th{color:#999;font-weight:500} .g{color:#0a8f4c} .r{color:#d1383d}
.cards{display:flex;gap:12px;margin:20px 0}.card{flex:1;border:1px solid #eee;border-radius:6px;padding:14px}
.card b{font-size:22px;display:block} button{background:#2383e2;color:#fff;border:0;border-radius:4px;padding:6px 12px;cursor:pointer}
.tag{background:#e3e2e0;border-radius:3px;padding:1px 6px;margin-right:3px;font-size:12px}
</style></head><body><nav>
<b>📈 TradeNotion</b><h4>WORKSPACE</h4>
<a href="/">📊 Dashboard</a><a href="/trades">📒 Trade Journal</a>
<h4>PAGES</h4>{% for p in nav %}<a href="/page/{{p.id}}" style="padding-left:{{8+p.depth*14}}px">{{p.icon}} {{p.title}}</a>{% endfor %}
<form method=post action="/page/new"><button style="margin-top:8px;width:100%">+ New page</button></form>
</nav><main>{{content|safe}}</main></body></html>"""

def nav_tree():
    rows = db().execute("SELECT id,parent_id,title,icon FROM pages ORDER BY id").fetchall()
    out = []
    def walk(pid, depth):
        for r in rows:
            if r["parent_id"] == pid:
                out.append({**dict(r), "depth": depth}); walk(r["id"], depth + 1)
    walk(None, 0); return out

def render(content, **kw):
    return render_template_string(BASE, nav=nav_tree(), content=render_template_string(content, **kw))

@app.route("/")
def dashboard():
    ts = db().execute("SELECT * FROM trades ORDER BY date,id").fetchall()
    closed = [(t, pnl(t)) for t in ts if pnl(t) is not None]
    total = sum(p for _, p in closed); wins = [p for _, p in closed if p > 0]; losses = [p for _, p in closed if p <= 0]
    eq, run = [], 0
    for t, p in closed: run += p; eq.append({"d": t["date"], "v": round(run, 2)})
    stats = dict(total=round(total, 2), n=len(closed),
                 wr=round(100 * len(wins) / len(closed), 1) if closed else 0,
                 pf=round(sum(wins) / abs(sum(losses)), 2) if losses and sum(losses) else "∞",
                 avgw=round(sum(wins) / len(wins), 2) if wins else 0,
                 avgl=round(sum(losses) / len(losses), 2) if losses else 0)
    by = {}
    for t, p in closed: by[t["strategy"] or "—"] = by.get(t["strategy"] or "—", 0) + p
    return render("""<h1>📊 Dashboard</h1><div class=cards>
<div class=card>Net P&L<b class="{{'g' if s.total>=0 else 'r'}}">{{s.total}}</b></div>
<div class=card>Trades<b>{{s.n}}</b></div><div class=card>Win rate<b>{{s.wr}}%</b></div>
<div class=card>Profit factor<b>{{s.pf}}</b></div><div class=card>Avg W / L<b>{{s.avgw}} / {{s.avgl}}</b></div></div>
<canvas id=eq height=100></canvas><h3>P&L by strategy</h3><table>{% for k,v in by.items() %}
<tr><td>{{k}}</td><td class="{{'g' if v>=0 else 'r'}}">{{v|round(2)}}</td></tr>{% endfor %}</table>
<script>const e={{eq|tojson}};new Chart(eq,{type:'line',data:{labels:e.map(x=>x.d),
datasets:[{label:'Equity',data:e.map(x=>x.v),fill:true,tension:.3}]}});</script>""", s=stats, eq=eq, by=by)

@app.route("/trades")
def trades():
    q, tag = request.args.get("q", ""), request.args.get("tag", "")
    sql, args = "SELECT * FROM trades WHERE symbol LIKE ? AND IFNULL(tags,'') LIKE ? ORDER BY date DESC,id DESC", (f"%{q}%", f"%{tag}%")
    rows = [(t, pnl(t)) for t in db().execute(sql, args).fetchall()]
    return render("""<h1>📒 Trade Journal</h1>
<form><input name=q placeholder="Symbol" value="{{q}}"> <input name=tag placeholder="Tag" value="{{tag}}"> <button>Filter</button></form><br>
<table><tr><th>Date</th><th>Symbol</th><th>Side</th><th>Qty</th><th>Entry</th><th>Exit</th><th>Fees</th><th>Strategy</th><th>Tags</th><th>P&L</th><th></th></tr>
<form method=post action="/trades/save"><tr><td><input type=date name=date value="{{today}}"></td><td><input name=symbol size=6 required></td>
<td><select name=side><option>LONG<option>SHORT</select></td><td><input name=qty size=4 required></td><td><input name=entry size=6 required></td>
<td><input name=exit size=6></td><td><input name=fees size=3 value=0></td><td><input name=strategy size=8></td><td><input name=tags size=8 placeholder="a,b"></td>
<td colspan=2><button>Add</button></td></tr></form>
{% for t,p in rows %}<tr><td>{{t.date}}</td><td><b>{{t.symbol}}</b></td><td>{{t.side}}</td><td>{{t.qty}}</td><td>{{t.entry}}</td><td>{{t.exit or 'open'}}</td>
<td>{{t.fees}}</td><td>{{t.strategy or ''}}</td><td>{% for x in (t.tags or '').split(',') if x %}<span class=tag>{{x}}</span>{% endfor %}</td>
<td class="{{'g' if p and p>0 else 'r'}}">{{p if p is not none else '—'}}</td>
<td><a href="/trades/{{t.id}}">edit</a></td></tr>{% endfor %}</table>""",
        rows=rows, q=q, tag=tag, today=datetime.date.today().isoformat())

@app.route("/trades/<int:tid>", methods=["GET", "POST"])
def trade_edit(tid):
    if request.method == "POST":
        if "delete" in request.form:
            db().execute("DELETE FROM trades WHERE id=?", (tid,))
        else:
            save_trade(request.form, tid)
        db().commit(); return redirect("/trades")
    t = db().execute("SELECT * FROM trades WHERE id=?", (tid,)).fetchone()
    return render("""<h1>{{t.symbol}} trade</h1><form method=post>{% for f in fields %}
<p>{{f}}<br><input name={{f}} value="{{t[f] if t[f] is not none else ''}}"></p>{% endfor %}
<p>notes (markdown)<br><textarea name=notes rows=8 cols=70>{{t.notes or ''}}</textarea></p>
<button>Save</button> <button name=delete value=1 style="background:#d1383d">Delete</button></form>""",
        t=t, fields=["date", "symbol", "side", "qty", "entry", "exit", "fees", "strategy", "tags"])

def num(v):
    try: return float(v)
    except (TypeError, ValueError): return None

def save_trade(f, tid=None):
    vals = (f.get("date"), f.get("symbol", "").upper(), f.get("side", "LONG").upper(), num(f.get("qty")),
            num(f.get("entry")), num(f.get("exit")), num(f.get("fees")) or 0, f.get("strategy"), f.get("tags"), f.get("notes"))
    if tid:
        db().execute("UPDATE trades SET date=?,symbol=?,side=?,qty=?,entry=?,exit=?,fees=?,strategy=?,tags=?,notes=? WHERE id=?", vals + (tid,))
    else:
        db().execute("INSERT INTO trades(date,symbol,side,qty,entry,exit,fees,strategy,tags,notes) VALUES(?,?,?,?,?,?,?,?,?,?)", vals)

@app.post("/trades/save")
def trade_add():
    save_trade(request.form); db().commit(); return redirect("/trades")

@app.post("/page/new")
def page_new():
    parent = request.args.get("parent", type=int)
    cur = db().execute("INSERT INTO pages(parent_id,title,updated) VALUES(?,?,?)",
                       (parent, "Untitled", datetime.datetime.now().isoformat(timespec="minutes")))
    db().commit(); return redirect(url_for("page", pid=cur.lastrowid))

@app.route("/page/<int:pid>")
def page(pid):
    p = db().execute("SELECT * FROM pages WHERE id=?", (pid,)).fetchone()
    if not p: return redirect("/")
    return render("""<div style="display:flex;gap:8px;align-items:center"><input id=i value="{{p.icon}}" size=2 style="font-size:28px;border:none">
<input class=title id=ti value="{{p.title}}"></div>
<small style="color:#999">Edited {{p.updated}} · <span id=st>saved</span> ·
<a href=# onclick="pv.hidden=!pv.hidden;b.hidden=!b.hidden;pv.innerHTML=marked.parse(b.value)">toggle preview</a> ·
<form method=post action="/page/new?parent={{p.id}}" style="display:inline"><button>+ Sub-page</button></form>
<form method=post action="/page/{{p.id}}/delete" style="display:inline"><button style="background:#d1383d">Delete</button></form></small><hr>
<textarea class=body id=b placeholder="Type markdown… (# heading, - list, [ ] todo)">{{p.body}}</textarea><div id=pv hidden></div>
<script>let tm;const save=()=>{st.textContent='saving…';clearTimeout(tm);tm=setTimeout(()=>
fetch('/api/page/{{p.id}}',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({title:ti.value,icon:i.value,body:b.value})}).then(()=>st.textContent='saved'),500)};
[ti,i,b].forEach(x=>x.addEventListener('input',save));</script>""", p=p)

@app.post("/api/page/<int:pid>")
def page_save(pid):
    d = request.get_json()
    db().execute("UPDATE pages SET title=?,icon=?,body=?,updated=? WHERE id=?",
                 (d["title"] or "Untitled", d["icon"] or "📄", d["body"], datetime.datetime.now().isoformat(timespec="minutes"), pid))
    db().commit(); return jsonify(ok=True)

@app.post("/page/<int:pid>/delete")
def page_delete(pid):
    db().execute("DELETE FROM pages WHERE id=? OR parent_id=?", (pid, pid)); db().commit(); return redirect("/")

if __name__ == "__main__":
    init(); app.run(debug=True)
