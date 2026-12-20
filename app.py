
"""TradeNotion (Streamlit) - Notion-style trading workspace.
Run:  pip install streamlit pandas  &&  streamlit run streamlit_app.py
"""
import sqlite3, datetime
import pandas as pd
import streamlit as st

DB = "tradenotion.db"
st.set_page_config(page_title="TradeNotion", page_icon="📈", layout="wide")


@st.cache_resource
def conn():
    c = sqlite3.connect(DB, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.executescript("""
    CREATE TABLE IF NOT EXISTS pages(id INTEGER PRIMARY KEY, parent_id INTEGER,
      title TEXT, icon TEXT DEFAULT '📄', body TEXT DEFAULT '', updated TEXT);
    CREATE TABLE IF NOT EXISTS trades(id INTEGER PRIMARY KEY, date TEXT, symbol TEXT,
      side TEXT, qty REAL, entry REAL, exit REAL, fees REAL DEFAULT 0,
      strategy TEXT, tags TEXT, notes TEXT);""")
    if not c.execute("SELECT 1 FROM pages").fetchone():
        c.execute("INSERT INTO pages(title,icon,body,updated) VALUES(?,?,?,?)",
                  ("Trading Plan", "🎯", "# My Rules\n- Risk max 1% per trade\n- No trades first 15 min\n\n## Setups\n- Breakout\n- Pullback to 20 EMA", now()))
        c.commit()
    return c


def now():
    return datetime.datetime.now().isoformat(timespec="minutes")


def q(sql, args=()):
    c = conn(); cur = c.execute(sql, args); c.commit(); return cur


def trades_df():
    df = pd.read_sql("SELECT * FROM trades ORDER BY date, id", conn())
    if df.empty:
        return df
    sign = df["side"].map({"LONG": 1, "SHORT": -1}).fillna(1)
    df["pnl"] = ((df["exit"] - df["entry"]) * sign * df["qty"] - df["fees"].fillna(0)).round(2)
    return df


def nav_tree():
    rows = q("SELECT id,parent_id,title,icon FROM pages ORDER BY id").fetchall()
    out = []
    def walk(pid, depth):
        for r in rows:
            if r["parent_id"] == pid:
                out.append((r["id"], depth, f'{r["icon"]} {r["title"]}')); walk(r["id"], depth + 1)
    walk(None, 0)
    return out


def new_page(parent=None):
    cur = q("INSERT INTO pages(parent_id,title,updated) VALUES(?,?,?)", (parent, "Untitled", now()))
    st.session_state.view = ("page", cur.lastrowid)


# ---------- sidebar ----------
if "view" not in st.session_state:
    st.session_state.view = ("dashboard", None)

with st.sidebar:
    st.markdown("### 📈 TradeNotion")
    st.caption("WORKSPACE")
    if st.button("📊 Dashboard", width="stretch"):
        st.session_state.view = ("dashboard", None)
    if st.button("📒 Trade Journal", width="stretch"):
        st.session_state.view = ("trades", None)
    st.caption("PAGES")
    for pid, depth, label in nav_tree():
        if st.button(("\u2003" * depth) + label, key=f"nav{pid}", width="stretch"):
            st.session_state.view = ("page", pid)
    st.button("➕ New page", on_click=new_page, width="stretch")

view, arg = st.session_state.view

# ---------- dashboard ----------
if view == "dashboard":
    st.title("📊 Dashboard")
    df = trades_df()
    closed = df.dropna(subset=["pnl"]) if not df.empty else df
    if closed.empty:
        st.info("No closed trades yet. Add some in the Trade Journal.")
    else:
        wins, losses = closed[closed.pnl > 0].pnl, closed[closed.pnl <= 0].pnl
        pf = round(wins.sum() / abs(losses.sum()), 2) if losses.sum() else "∞"
        c = st.columns(5)
        c[0].metric("Net P&L", f"{closed.pnl.sum():,.2f}")
        c[1].metric("Trades", len(closed))
        c[2].metric("Win rate", f"{100 * len(wins) / len(closed):.1f}%")
        c[3].metric("Profit factor", pf)
        c[4].metric("Avg W / L", f"{wins.mean() if len(wins) else 0:.2f} / {losses.mean() if len(losses) else 0:.2f}")
        st.subheader("Equity curve")
        eq = closed.assign(equity=closed.pnl.cumsum())
        st.area_chart(eq.set_index("date")["equity"])
        st.subheader("P&L by strategy")
        st.bar_chart(closed.fillna({"strategy": "—"}).groupby("strategy").pnl.sum())

# ---------- trade journal ----------
elif view == "trades":
    st.title("📒 Trade Journal")
    with st.expander("➕ Add trade", expanded=True):
        with st.form("add", clear_on_submit=True):
            c = st.columns(5)
            date = c[0].date_input("Date", datetime.date.today())
            sym = c[1].text_input("Symbol")
            side = c[2].selectbox("Side", ["LONG", "SHORT"])
            qty = c[3].number_input("Qty", min_value=0.0, step=1.0)
            entry = c[4].number_input("Entry", min_value=0.0, format="%.4f")
            c = st.columns(5)
            ex = c[0].text_input("Exit (blank = open)")
            fees = c[1].number_input("Fees", min_value=0.0)
            strat = c[2].text_input("Strategy")
            tags = c[3].text_input("Tags (a,b)")
            notes = st.text_area("Notes (markdown)")
            if st.form_submit_button("Add trade"):
                if not sym or qty <= 0:
                    st.error("Symbol and qty are required.")
                else:
                    try: exv = float(ex) if ex.strip() else None
                    except ValueError: exv = None
                    q("INSERT INTO trades(date,symbol,side,qty,entry,exit,fees,strategy,tags,notes) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (date.isoformat(), sym.upper(), side, qty, entry, exv, fees, strat, tags, notes))
                    st.rerun()

    c = st.columns(2)
    fs, ft = c[0].text_input("Filter symbol"), c[1].text_input("Filter tag")
    df = trades_df()
    if df.empty:
        st.info("No trades yet.")
    else:
        if fs: df = df[df.symbol.str.contains(fs, case=False, na=False)]
        if ft: df = df[df.tags.fillna("").str.contains(ft, case=False)]
        df = df.sort_values(["date", "id"], ascending=False)
        df["date"] = pd.to_datetime(df["date"])
        st.caption("Edit cells directly, select rows and press Delete to remove them, then Save.")
        edited = st.data_editor(
            df, hide_index=True, width="stretch", num_rows="dynamic", key="ed",
            disabled=["id", "pnl"],
            column_config={
                "side": st.column_config.SelectboxColumn("side", options=["LONG", "SHORT"]),
                "date": st.column_config.DateColumn("date"),
                "pnl": st.column_config.NumberColumn("P&L", format="%.2f"),
            })
        if st.button("💾 Save changes", type="primary"):
            keep = set(edited["id"].dropna().astype(int))
            for tid in set(df["id"].astype(int)) - keep:
                q("DELETE FROM trades WHERE id=?", (tid,))
            for _, r in edited.iterrows():
                d = pd.to_datetime(r["date"]).date().isoformat() if pd.notna(r["date"]) else None
                vals = (d, str(r["symbol"] or "").upper(), r["side"] or "LONG", r["qty"], r["entry"],
                        None if pd.isna(r["exit"]) else r["exit"], 0 if pd.isna(r["fees"]) else r["fees"],
                        r["strategy"], r["tags"], r["notes"])
                if pd.notna(r["id"]):
                    q("UPDATE trades SET date=?,symbol=?,side=?,qty=?,entry=?,exit=?,fees=?,strategy=?,tags=?,notes=? WHERE id=?",
                      vals + (int(r["id"]),))
                elif r["symbol"]:
                    q("INSERT INTO trades(date,symbol,side,qty,entry,exit,fees,strategy,tags,notes) VALUES(?,?,?,?,?,?,?,?,?,?)", vals)
            st.success("Saved"); st.rerun()

# ---------- page ----------
elif view == "page":
    p = q("SELECT * FROM pages WHERE id=?", (arg,)).fetchone()
    if not p:
        st.session_state.view = ("dashboard", None); st.rerun()
    c = st.columns([1, 10])
    icon = c[0].text_input("Icon", p["icon"], key=f"i{arg}", label_visibility="collapsed")
    title = c[1].text_input("Title", p["title"], key=f"t{arg}", label_visibility="collapsed")
    st.caption(f"Edited {p['updated']}")
    tab_edit, tab_view = st.tabs(["✏️ Edit", "👁 Preview"])
    body = tab_edit.text_area("Body", p["body"], height=400, key=f"b{arg}", label_visibility="collapsed",
                              placeholder="Type markdown… (# heading, - list, - [ ] todo)")
    tab_view.markdown(body)
    if (title, icon, body) != (p["title"], p["icon"], p["body"]):  # autosave on change
        q("UPDATE pages SET title=?,icon=?,body=?,updated=? WHERE id=?",
          (title or "Untitled", icon or "📄", body, now(), arg))
        st.rerun()
    c = st.columns(6)
    c[0].button("➕ Sub-page", on_click=new_page, args=(arg,))
    if c[1].button("🗑 Delete"):
        q("DELETE FROM pages WHERE id=? OR parent_id=?", (arg, arg))
        st.session_state.view = ("dashboard", None); st.rerun()
