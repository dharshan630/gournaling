"""TradeNotion (Streamlit) - Notion-style trading workspace.
Run:  python -m pip install 'streamlit>=1.68' pandas Pillow
      python -m streamlit run streamlit_app.py
"""
import datetime
import sqlite3
from contextlib import closing, contextmanager
from html import escape
from io import BytesIO

import altair as alt  # Installed by Streamlit.
import pandas as pd
import streamlit as st
from PIL import Image

DB = "tradenotion.db"
SCREENSHOT_MB = 5
SCREENSHOT_FORMATS = ("PNG", "JPEG", "WEBP")
SCREENSHOT_MAX_SIDE = 6000
SCREENSHOT_MAX_PIXELS = 16_000_000
SCREENSHOT_HELP = "PNG, JPEG or WebP · up to 5 MB · max. 6,000 px per side and 16 megapixels."
# Trade details + Review & Reflection fields (nullable columns added by a safe migration).
REVIEW_COLUMNS = [("session", "TEXT"), ("entry_time", "TEXT"), ("exit_time", "TEXT"), ("stop_loss", "REAL"),
                  ("take_profit", "REAL"), ("planned_setup", "TEXT"), ("followed_plan", "TEXT"),
                  ("setup_rating", "TEXT"), ("execution_quality", "TEXT"), ("confluences", "TEXT"),
                  ("trade_management", "TEXT"), ("mistakes", "TEXT"), ("entry_emotion", "TEXT"),
                  ("exit_emotion", "TEXT"), ("reflection", "TEXT")]
REVIEW_NAMES = [n for n, _ in REVIEW_COLUMNS]
BASE_NAMES = ["date", "symbol", "side", "qty", "entry", "exit", "fees", "strategy", "tags", "notes"]
INSERT_TRADE = (f"INSERT INTO trades({','.join(BASE_NAMES + REVIEW_NAMES)}) "
                f"VALUES({','.join('?' * len(BASE_NAMES + REVIEW_NAMES))})")
SESSIONS = ["Asia", "London", "New York", "London / NY overlap", "Other"]
YES_NO = ["Yes", "No"]
SETUP_RATINGS = ["A+", "A", "B", "C", "D", "F"]
EXECUTION = ["Excellent", "Good", "Average", "Poor"]
MANAGEMENT = ["Held to target", "Exited before target", "Moved stop to break-even", "Trailed stop", "Stopped out", "Manual exit"]
EMOTIONS = ["Calm", "Confident", "Satisfied", "Neutral", "Anxious", "Fearful", "FOMO", "Greedy", "Frustrated", "Impatient"]

# Theme is embedded so this single file works without .streamlit/config.toml.
for _key, _value in {"theme.base": "light", "theme.primaryColor": "#7c5cf5", "theme.backgroundColor": "#f6f5fb",
                     "theme.secondaryBackgroundColor": "#ffffff", "theme.textColor": "#16151d",
                     "client.toolbarMode": "minimal", "server.maxUploadSize": 50}.items():
    try:
        st.config.set_option(_key, _value)
    except Exception:
        pass
st.set_page_config(page_title="TradeNotion", page_icon="📈", layout="wide")

GLOBAL_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
:root { --ef-accent:#7c5cf5; --ef-accent2:#a78bfa; --ef-bg:#f6f5fb; --ef-card:#ffffff; --ef-line:#e7e5ef;
  --ef-text:#16151d; --ef-muted:#6b6880; --ef-pos:#16a36a; --ef-neg:#e5484d; --ef-pos-bg:#e3f5ec; --ef-neg-bg:#fde8e8; }
html, body, .stApp, [class*="st-"], button, input, textarea { font-family: 'Inter', system-ui, sans-serif; }
.stApp { background: var(--ef-bg) !important; color: var(--ef-text); }
[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stStatusWidget"],
[data-testid="stAppDeployButton"], .stDeployButton, #MainMenu, footer { display: none !important; }
.ef-nav { position: fixed; top: 0; left: 0; right: 0; height: 60px; z-index: 1000002; box-sizing: border-box;
  display: flex; align-items: center; padding: 0 10.8%; background: #fafafa; border-top: 3px solid #26252b;
  border-bottom: 1px solid #e6e4ec; box-shadow: 0 2px 8px rgba(20,16,50,.05); }
.ef-nav a { text-decoration: none !important; }
.ef-logo { display: flex; align-items: center; gap: .45rem; color: #1c1b22 !important; font-weight: 600; font-size: 1.22rem; letter-spacing: -.01em; }
.ef-links { flex: 1; display: flex; justify-content: center; gap: 2.55rem; }
.ef-links a { color: #1c1b22 !important; font-weight: 600; font-size: .98rem; }
.ef-links a:hover, .ef-login:hover { color: #7c5cf5 !important; }
.ef-caret { font-size: .7rem; margin-left: .2rem; vertical-align: 2px; }
.ef-actions { display: flex; align-items: center; gap: .7rem; }
.ef-login { color: #1c1b22 !important; font-weight: 600; font-size: 1.02rem; }
.ef-signup { background: #8b5cf6; color: #fff !important; font-weight: 700; font-size: 1.02rem; padding: .5rem .7rem; border-radius: 14px; }
.ef-signup:hover { background: #7c3aed; }
[data-testid="stSidebar"] { top: 60px !important; height: calc(100vh - 60px) !important; background: #ffffff !important;
  border-right: 1px solid var(--ef-line) !important; }
[data-testid="stMain"] .block-container, [data-testid="stMainBlockContainer"] { padding-top: 5.6rem !important; }
@media (max-width: 900px) { .ef-links { display: none; } .ef-nav { padding: 0 1rem; justify-content: space-between; } }
[data-testid="stSidebar"] h3 { color: var(--ef-text) !important; font-weight: 700; letter-spacing: -.02em; }
[data-testid="stSidebar"] .stButton button { background: transparent !important; border: 1px solid transparent !important;
  box-shadow: none !important; justify-content: flex-start !important; text-align: left; border-radius: 10px !important; color: #3b3950 !important; font-weight: 600; }
[data-testid="stSidebar"] .stButton button > div { justify-content: flex-start !important; width: 100%; }
[data-testid="stSidebar"] .stButton button:hover { background: #f1edff !important; color: var(--ef-accent) !important; }
h1 { font-weight: 800 !important; letter-spacing: -.03em !important; color: var(--ef-text) !important; }
.stButton button, .stFormSubmitButton button, .stDownloadButton button {
  border-radius: 10px !important; border: 1px solid var(--ef-line) !important; background: #fff !important;
  color: var(--ef-text) !important; font-weight: 600; box-shadow: 0 1px 2px rgba(20,16,50,.05); }
.stButton button:hover, .stFormSubmitButton button:hover { border-color: var(--ef-accent) !important; color: var(--ef-accent) !important; }
button[kind="primary"], button[kind="primaryFormSubmit"] { background: var(--ef-accent) !important; border: 0 !important;
  color: #fff !important; border-radius: 999px !important; box-shadow: 0 6px 18px rgba(124,92,245,.3); }
button[kind="primary"]:hover, button[kind="primaryFormSubmit"]:hover { background: #6a48ee !important; color:#fff !important; }
[data-testid="stExpander"] details, [data-testid="stForm"] { background: var(--ef-card); border: 1px solid var(--ef-line) !important;
  border-radius: 14px !important; box-shadow: 0 8px 24px rgba(30,20,80,.06); }
[data-testid="stMetric"] { background: var(--ef-card); border: 1px solid var(--ef-line); border-radius: 14px; padding: 1rem; }
input, textarea, [data-baseweb="select"] > div { border-radius: 8px !important; }
[data-baseweb="input"]:focus-within, [data-baseweb="textarea"]:focus-within { box-shadow: 0 0 0 2px rgba(124,92,245,.3) !important; }
.stTabs [data-baseweb="tab-list"] { gap: .3rem; background: #fff; padding: .25rem; border-radius: 10px; border: 1px solid var(--ef-line); width: fit-content; }
.stTabs [data-baseweb="tab"] { border-radius: 8px; padding: .3rem .9rem; height: auto; }
.stTabs [aria-selected="true"] { background: var(--ef-accent); color: #fff !important; }
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] { display: none; }
[data-testid="stDataFrame"], [data-testid="stDataEditor"] { border: 1px solid var(--ef-line); border-radius: 12px; overflow: hidden; background:#fff; }
[data-testid="stFileUploaderDropzone"] { border: 2px dashed #c9bdfb !important; border-radius: 14px !important;
  background: #f7f4ff !important; padding: 1.4rem !important; }
[data-testid="stFileUploaderDropzone"]:hover { border-color: var(--ef-accent) !important; }
.st-key-tn_dropzone { background: var(--ef-card); border: 1px solid var(--ef-line); border-radius: 16px; padding: 1rem 1.2rem; }
[class*="st-key-tn_thumb_"] { background: #fff !important; border-radius: 14px !important; box-shadow: 0 4px 14px rgba(30,20,80,.06);
  transition: transform .2s ease, box-shadow .2s ease; }
[class*="st-key-tn_thumb_"]:hover { transform: translateY(-3px); box-shadow: 0 12px 28px rgba(30,20,80,.12), 0 0 0 1px var(--ef-accent2); }
[class*="st-key-tn_thumb_"] img { border-radius: 10px; aspect-ratio: 16/10; object-fit: cover; }
[class*="st-key-tn_thumb_"] input { font-size: .82rem; }
.tn-section { margin: 1.6rem 0 .6rem; }
.tn-section h2 { margin: .4rem 0 .15rem; font-weight: 800; letter-spacing: -.03em; color: var(--ef-text); }
.tn-section p { color: var(--ef-muted); margin: 0; }
.tn-pill { display: inline-block; padding: .2rem .65rem; border-radius: 999px; font-size: .72rem; font-weight: 700;
  letter-spacing: .06em; text-transform: uppercase; color: var(--ef-accent); background: #efeaff; }
::-webkit-scrollbar { width: 10px; height: 10px; } ::-webkit-scrollbar-thumb { background: #d4ccf5; border-radius: 8px; }
</style>
"""
st.html(GLOBAL_CSS)
st.html("""<nav class="ef-nav" aria-label="Main">
  <a class="ef-logo" href="?nav=dashboard" target="_self"><svg width="34" height="34" viewBox="0 0 34 34" aria-hidden="true">
    <defs><linearGradient id="efg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#a78bfa"/><stop offset="1" stop-color="#5b21b6"/></linearGradient></defs>
    <rect x="7" y="3" width="17" height="17" rx="4" transform="rotate(45 15.5 11.5)" fill="url(#efg)"/>
    <rect x="11" y="13" width="15" height="15" rx="3.5" transform="rotate(45 18.5 20.5)" fill="#6d28d9" opacity=".9"/>
    <rect x="14" y="16" width="6" height="6" rx="1" transform="rotate(45 17 19)" fill="#fff"/></svg>TradeNotion</a>
  <div class="ef-links"><a href="?nav=dashboard" target="_self">Dashboard<span class="ef-caret">^</span></a>
    <a href="?nav=journal" target="_self">Journal</a><a href="?nav=calendar" target="_self">P&amp;L Calendar</a>
    <a href="?nav=plan" target="_self">Pages<span class="ef-caret">^</span></a></div>
  <div class="ef-actions"><a class="ef-login" href="?nav=newpage" target="_self">New Page</a>
    <a class="ef-signup" href="?nav=journal" target="_self">Add Trade</a></div>
</nav>""")


def open_database():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    return c


@st.cache_resource
def initialize_database():
    with closing(open_database()) as c, c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS pages(id INTEGER PRIMARY KEY, parent_id INTEGER,
          title TEXT, icon TEXT DEFAULT '📄', body TEXT DEFAULT '', updated TEXT);
        CREATE TABLE IF NOT EXISTS trades(id INTEGER PRIMARY KEY, date TEXT, symbol TEXT,
          side TEXT, qty REAL, entry REAL, exit REAL, fees REAL DEFAULT 0,
          strategy TEXT, tags TEXT, notes TEXT);
        CREATE TABLE IF NOT EXISTS trade_screenshots(
          trade_id INTEGER PRIMARY KEY REFERENCES trades(id) ON DELETE CASCADE,
          data BLOB NOT NULL, format TEXT NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS trade_images(id INTEGER PRIMARY KEY,
          trade_id INTEGER NOT NULL REFERENCES trades(id) ON DELETE CASCADE,
          data BLOB NOT NULL, format TEXT NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL,
          caption TEXT DEFAULT '', created TEXT);
        CREATE INDEX IF NOT EXISTS idx_trade_images_trade ON trade_images(trade_id);""")
        # Safe migration: add only the review columns this database is missing (all nullable).
        existing = {row[1] for row in c.execute("PRAGMA table_info(trades)")}
        for name, kind in REVIEW_COLUMNS:
            if name not in existing:
                c.execute(f"ALTER TABLE trades ADD COLUMN {name} {kind}")
        # One-time, non-destructive copy of legacy single screenshots into the gallery table.
        if c.execute("PRAGMA user_version").fetchone()[0] < 1:
            c.execute("""INSERT INTO trade_images(trade_id,data,format,width,height,caption,created)
                         SELECT trade_id,data,format,width,height,'',? FROM trade_screenshots""", (now(),))
            c.execute("PRAGMA user_version = 1")
        if not c.execute("SELECT 1 FROM pages").fetchone():
            c.execute("INSERT INTO pages(title,icon,body,updated) VALUES(?,?,?,?)",
                      ("Trading Plan", "🎯", "# My Rules\n- Risk max 1% per trade\n- No trades first 15 min\n\n## Setups\n- Breakout\n- Pullback to 20 EMA", now()))


@contextmanager
def database():
    initialize_database()
    # A connection is scoped to each operation so another session cannot commit its transaction.
    with closing(open_database()) as c, c:
        yield c


def now():
    return datetime.datetime.now().isoformat(timespec="minutes")


def q(sql, args=()):
    with database() as c:
        return c.execute(sql, args).lastrowid


def query(sql, args=(), *, one=False):
    with database() as c:
        cur = c.execute(sql, args)
        return cur.fetchone() if one else cur.fetchall()


def trades_df():
    with database() as c:
        df = pd.read_sql("SELECT * FROM trades ORDER BY date, id", c)
    if df.empty:
        return df
    sign = df["side"].map({"LONG": 1, "SHORT": -1}).fillna(1)
    df["pnl"] = ((df["exit"] - df["entry"]) * sign * df["qty"] - df["fees"].fillna(0)).round(2)
    return df


def nav_tree():
    rows = query("SELECT id,parent_id,title,icon FROM pages ORDER BY id")
    out = []
    def walk(pid, depth):
        for r in rows:
            if r["parent_id"] == pid:
                out.append((r["id"], depth, f'{r["icon"]} {r["title"]}')); walk(r["id"], depth + 1)
    walk(None, 0)
    return out


def new_page(parent=None):
    page_id = q("INSERT INTO pages(parent_id,title,updated) VALUES(?,?,?)", (parent, "Untitled", now()))
    st.session_state.view = ("page", page_id)


# ---------- trade screenshots ----------
class InvalidScreenshot(ValueError):
    pass


def validate_screenshot(upload):
    """Return the original bytes and verified metadata; never use the upload name or MIME."""
    if not 0 < upload.size <= SCREENSHOT_MB * 1024**2:
        raise InvalidScreenshot("Choose a screenshot no larger than 5 MB.")
    data = upload.getvalue()
    try:
        with Image.open(BytesIO(data), formats=SCREENSHOT_FORMATS) as image:
            width, height = image.size
            if (not 0 < width <= SCREENSHOT_MAX_SIDE or not 0 < height <= SCREENSHOT_MAX_SIDE
                    or width * height > SCREENSHOT_MAX_PIXELS):
                raise InvalidScreenshot("Resize the screenshot to at most 6,000 px per side and 16 megapixels.")
            if getattr(image, "is_animated", False):
                raise InvalidScreenshot("Choose a still image, not an animated file.")
            image_format = image.format
            image.verify()
        # verify() checks the file structure; a separate full decode catches damaged pixel data.
        with Image.open(BytesIO(data), formats=SCREENSHOT_FORMATS) as image:
            image.load()
    except InvalidScreenshot:
        raise
    except Image.DecompressionBombError as exc:
        raise InvalidScreenshot("The screenshot dimensions are too large.") from exc
    except (OSError, SyntaxError, EOFError, ValueError) as exc:
        raise InvalidScreenshot("This file is not a readable PNG, JPEG or WebP screenshot.") from exc
    return data, image_format, width, height


def write_screenshot(c, trade_id, screenshot):
    c.execute("""INSERT INTO trade_screenshots(trade_id,data,format,width,height) VALUES(?,?,?,?,?)
                 ON CONFLICT(trade_id) DO UPDATE SET data=excluded.data, format=excluded.format,
                   width=excluded.width, height=excluded.height""", (trade_id, *screenshot))


def add_images(c, trade_id, screenshots, caption=""):
    for shot in screenshots:
        c.execute("INSERT INTO trade_images(trade_id,data,format,width,height,caption,created) VALUES(?,?,?,?,?,?,?)",
                  (trade_id, *shot, caption, now()))


def create_trade(values, screenshots=()):
    with database() as c:
        trade_id = c.execute(INSERT_TRADE, values).lastrowid
        add_images(c, trade_id, screenshots)


def validate_many(uploads):
    """Validate every upload; return (good screenshots, error messages)."""
    good, errors = [], []
    for up in uploads or []:
        try:
            good.append(validate_screenshot(up))
        except InvalidScreenshot as exc:
            errors.append(f"{up.name}: {exc}")
    return good, errors


@st.dialog("Screenshot", width="large")
def enlarge(image_id):
    row = query("SELECT * FROM trade_images WHERE id=?", (image_id,), one=True)
    if row is None:
        st.warning("This screenshot was removed."); return
    st.image(row["data"], output_format="JPEG" if row["format"] == "JPEG" else "PNG", width="stretch")
    st.caption(f"{row['caption'] or 'No caption'} · {row['format']} · {row['width']:,} × {row['height']:,} px"
               f" · {len(row['data']) / 1024:,.1f} KB · added {row['created'] or '—'}")


@st.fragment
def trade_screenshots(trades):
    st.html('<div class="tn-section"><span class="tn-pill">📸 Gallery</span><h2>Trade screenshots</h2>'
            '<p>Attach as many chart screenshots as you like to any trade.</p></div>')
    if trades.empty:
        st.caption("Add a trade to attach or view its screenshots here.")
        return
    counts = {r["trade_id"]: r["n"] for r in query("SELECT trade_id, COUNT(*) n FROM trade_images GROUP BY trade_id")}
    labels = {
        trade.id: f"{trade.date or 'Undated'} · {trade.symbol or 'No symbol'} · {trade.side or '—'} · #{trade.id}"
                  + (f"  📸 {counts[trade.id]}" if counts.get(trade.id) else "")
        for trade in trades.itertuples(index=False)
    }
    trade_id = st.selectbox("Trade", list(labels), format_func=labels.__getitem__, index=None,
                            placeholder="Choose a trade", key="screenshot_trade")
    notice = st.session_state.pop("screenshot_notice", None)
    if trade_id is None:
        return
    if notice and notice[0] == trade_id:
        st.toast(notice[1], icon="✅")
    version = st.session_state.get("screenshot_upload_version", 0)
    with st.container(key="tn_dropzone"):
        with st.form(f"trade_screenshot_{trade_id}_{version}", border=False):
            uploads = st.file_uploader("Drop screenshots here", help=SCREENSHOT_HELP, max_upload_size=SCREENSHOT_MB,
                                       accept_multiple_files=True, type=["png", "jpg", "jpeg", "webp"])
            caption = st.text_input("Caption (optional, applied to this batch)", placeholder="e.g. Entry on 5m chart")
            if st.form_submit_button("⬆️ Upload screenshots", type="primary"):
                good, errors = validate_many(uploads)
                for e in errors:
                    st.error(e)
                if not uploads:
                    st.error("Choose at least one screenshot first.")
                elif good:
                    try:
                        with database() as c:
                            add_images(c, trade_id, good, caption.strip())
                    except sqlite3.IntegrityError:
                        st.error("This trade no longer exists. Reopen the journal to refresh the list.")
                    else:
                        st.session_state.screenshot_upload_version = version + 1
                        st.session_state.screenshot_notice = (trade_id, f"{len(good)} screenshot(s) saved.")
                        if not errors:
                            st.rerun(scope="fragment")
    images = query("SELECT id,caption,format,width,height,created,data FROM trade_images WHERE trade_id=? ORDER BY id",
                   (trade_id,))
    if not images:
        st.info("No screenshots attached to this trade yet.")
        return
    st.caption(f"{len(images)} screenshot(s) · click 🔍 to enlarge")
    cols = st.columns(3, gap="medium")
    for i, img in enumerate(images):
        with cols[i % 3], st.container(key=f"tn_thumb_{img['id']}", border=True):
            st.image(img["data"], output_format="JPEG" if img["format"] == "JPEG" else "PNG", width="stretch")
            new_cap = st.text_input("Caption", img["caption"] or "", key=f"cap_{img['id']}",
                                    label_visibility="collapsed", placeholder="Add a caption…")
            if new_cap != (img["caption"] or ""):
                q("UPDATE trade_images SET caption=? WHERE id=?", (new_cap, img["id"]))
            st.caption(f"{img['width']:,}×{img['height']:,} · {len(img['data']) / 1024:,.0f} KB")
            b = st.columns(2)
            if b[0].button("🔍 Enlarge", key=f"zoom_{img['id']}", width="stretch"):
                enlarge(img["id"])
            if b[1].button("🗑 Delete", key=f"del_{img['id']}", width="stretch"):
                q("DELETE FROM trade_images WHERE id=?", (img["id"],))
                st.session_state.screenshot_notice = (trade_id, "Screenshot removed.")
                st.rerun(scope="fragment")



# ---------- trade details + review & reflection ----------
def _blank(v):
    return v is None or (isinstance(v, float) and pd.isna(v)) or (isinstance(v, str) and not v.strip())


def _opt(options, value):
    return options.index(value) if not _blank(value) and value in options else None


def review_fields(prefix, t=None):
    """Widgets for the Trade details / Review & Reflection fields. Returns a dict of column -> value."""
    t = t or {}
    v = {}
    st.markdown("**Trade details**")
    c = st.columns(5)
    v["session"] = c[0].selectbox("Session", SESSIONS, index=_opt(SESSIONS, t.get("session")), placeholder="—", key=f"{prefix}_session")
    v["entry_time"] = c[1].text_input("Entry time (HH:MM)", "" if _blank(t.get("entry_time")) else t["entry_time"], key=f"{prefix}_et")
    v["exit_time"] = c[2].text_input("Exit time (HH:MM)", "" if _blank(t.get("exit_time")) else t["exit_time"], key=f"{prefix}_xt")
    v["stop_loss"] = c[3].number_input("Stop loss", min_value=0.0, value=None if _blank(t.get("stop_loss")) else float(t["stop_loss"]),
                                       format="%.5f", key=f"{prefix}_sl")
    v["take_profit"] = c[4].number_input("Take profit", min_value=0.0, value=None if _blank(t.get("take_profit")) else float(t["take_profit"]),
                                         format="%.5f", key=f"{prefix}_tp")
    st.markdown("**Review & Reflection**")
    c = st.columns(2)
    v["planned_setup"] = c[0].text_input("Which plan did you intend to follow?", t.get("planned_setup") or "", key=f"{prefix}_plan")
    v["followed_plan"] = c[1].segmented_control("Did you follow your trade plan?", YES_NO, default=t.get("followed_plan") if t.get("followed_plan") in YES_NO else None, key=f"{prefix}_fp")
    c = st.columns(2)
    v["setup_rating"] = c[0].segmented_control("Setup quality", SETUP_RATINGS, default=t.get("setup_rating") if t.get("setup_rating") in SETUP_RATINGS else None, key=f"{prefix}_sr")
    v["execution_quality"] = c[1].segmented_control("Execution quality", EXECUTION, default=t.get("execution_quality") if t.get("execution_quality") in EXECUTION else None, key=f"{prefix}_eq")
    c = st.columns(2)
    v["confluences"] = c[0].text_input("Entry confluences", t.get("confluences") or "", key=f"{prefix}_conf")
    v["trade_management"] = c[1].selectbox("Trade management", MANAGEMENT, index=_opt(MANAGEMENT, t.get("trade_management")), placeholder="—", key=f"{prefix}_tm")
    c = st.columns([2, 1, 1])
    v["mistakes"] = c[0].text_input("Mistakes", t.get("mistakes") or "", key=f"{prefix}_mis")
    v["entry_emotion"] = c[1].selectbox("Entry emotion", EMOTIONS, index=_opt(EMOTIONS, t.get("entry_emotion")), placeholder="—", key=f"{prefix}_ee")
    v["exit_emotion"] = c[2].selectbox("Exit emotion", EMOTIONS, index=_opt(EMOTIONS, t.get("exit_emotion")), placeholder="—", key=f"{prefix}_xe")
    v["reflection"] = st.text_area("Add a note or reflection", t.get("reflection") or "", height=80, key=f"{prefix}_ref")
    return {k: (None if _blank(x) else (x.strip() if isinstance(x, str) else x)) for k, x in v.items()}


def money(value):
    if _blank(value):
        return "—"
    return f"{'+' if value > 0 else '−' if value < 0 else ''}${abs(value):,.2f}"


def _price(value):
    return "—" if _blank(value) else f"{value:,.5f}".rstrip("0").rstrip(".") if abs(value) < 1000 else f"{value:,.2f}"


def _duration(t):
    try:
        a = datetime.datetime.strptime(str(t.get("entry_time")).strip(), "%H:%M")
        b = datetime.datetime.strptime(str(t.get("exit_time")).strip(), "%H:%M")
    except (TypeError, ValueError):
        return "—"
    mins = int((b - a).total_seconds() // 60) % (24 * 60)
    return f"{mins // 60} hr {mins % 60} min" if mins >= 60 else f"{mins} min"


def trade_details_html(t):
    e = lambda x, f="—": escape(display_text(x, f))
    side = t.get("side") or "LONG"
    gross = None if _blank(t.get("pnl")) else t["pnl"] + (0 if _blank(t.get("fees")) else t["fees"])
    risk = None
    if not _blank(t.get("stop_loss")) and not _blank(t.get("entry")) and not _blank(t.get("qty")):
        risk = abs(t["entry"] - t["stop_loss"]) * t["qty"]
    r_mult = f"{t['pnl'] / risk:+.2f}R" if risk and not _blank(t.get("pnl")) else "—"
    row = lambda k, val, cls="": f"<div class='tn-dl'><span>{k}</span><b class='{cls}'>{val}</b></div>"
    try:
        nice_date = datetime.date.fromisoformat(str(t.get("date"))[:10]).strftime("%a, %b %d, %Y")
    except ValueError:
        nice_date = "Undated"
    return f"""<div class="tn-card tn-details"><h3>Trade details</h3>
      <div class="tn-net {pnl_class(t.get('pnl') or 0)}">{money(t.get('pnl')) if not _blank(t.get('pnl')) else 'Open'}</div><div class="tn-cap">Net PnL</div>
      <div class="tn-trio"><div><b>{e(t.get('symbol'))}</b><span>Instrument</span></div>
        <div><b>{'↑ Buy' if side == 'LONG' else '↓ Sell'}</b><span>Direction</span></div>
        <div><b>{_price(t.get('qty'))}</b><span>Lot size</span></div></div>
      <div class="tn-cap">Context</div>{row('Date', nice_date)}{row('Session', e(t.get('session')))}
      {row('Duration', f"{_duration(t)}<br><small>(Start {e(t.get('entry_time'))} — End {e(t.get('exit_time'))})</small>" if _duration(t) != '—' else '—')}
      <div class="tn-cap">Execution</div>{row('Entry / Exit Price', f"{_price(t.get('entry'))} / {_price(t.get('exit'))}")}
      {row('Stop Loss', _price(t.get('stop_loss')))}{row('Take Profit', _price(t.get('take_profit')))}
      <div class="tn-cap">Performance</div>{row('Risk ($)', money(risk) if risk else '—')}{row('Return (R)', r_mult)}
      <div class="tn-cap">P&amp;L Breakdown</div>{row('Gross PnL', money(gross))}
      {row('Commission', money(-t['fees']) if not _blank(t.get('fees')) and t['fees'] else '$0.00')}
      {row('Net PnL', money(t.get('pnl')), pnl_class(t.get('pnl') or 0))}</div>"""


def review_html(t):
    e = lambda x: escape(display_text(x, "—"))
    pills = lambda opts, val: "".join(f"<span class='tn-chip{' on' if o == val else ''}'>{escape(o)}</span>" for o in opts)
    box = lambda label, val: f"<div><div class='tn-q'>{label}</div><div class='tn-box'>{e(val)}</div></div>"
    return f"""<div class="tn-card tn-review"><h3>Review &amp; Reflection</h3><div class="tn-rgrid">
      {box('Which plan did you intend to follow?', t.get('planned_setup'))}
      <div><div class='tn-q'>Did you follow your trade plan?</div>{pills(YES_NO, t.get('followed_plan'))}</div>
      <div><div class='tn-q'>Setup Quality</div>{pills(SETUP_RATINGS, t.get('setup_rating'))}</div>
      <div><div class='tn-q'>Execution Quality</div>{pills(EXECUTION, t.get('execution_quality'))}</div>
      {box('Entry Confluences', t.get('confluences'))}{box('Trade Management', t.get('trade_management'))}
      {box('Mistakes', t.get('mistakes'))}<div class="tn-two">{box('Entry emotion', t.get('entry_emotion'))}{box('Exit Emotion', t.get('exit_emotion'))}</div>
      </div>{box('Add a note or reflection', t.get('reflection'))}</div>"""


def trade_showcase(closed):
    """Right-hand panel from the reference: calendar on top, trade details + review underneath."""
    with st.container(key="tn_showcase"):
        pnl_calendar(closed)
        ordered = closed.sort_values(["date", "id"], ascending=False)
        labels = {int(r.id): f"{diary_date(r.date)} · {display_text(r.symbol, 'No symbol')} · {pnl_text(r.pnl)} · #{int(r.id)}"
                  for r in ordered.itertuples(index=False)}
        tid = st.selectbox("Review trade", list(labels), format_func=labels.__getitem__, key="tn_review_trade")
        t = ordered[ordered["id"] == tid].iloc[0].to_dict()
        left, right = st.columns([1, 1.55], gap="small")
        left.html(trade_details_html(t))
        with right:
            img = query("SELECT data, format FROM trade_images WHERE trade_id=? ORDER BY id LIMIT 1", (tid,), one=True)
            if img:
                with st.container(key="tn_snapshot"):
                    st.html("<h3 class='tn-h3'>Trade Snapshot</h3><p class='tn-cap2'>Your entry and exit on the chart</p>")
                    st.image(img["data"], width="stretch")
            st.html(review_html(t))
        if st.button("✏️ Edit details & review", key="tn_edit_review"):
            st.session_state.view = ("trades", None)
            st.session_state.review_trade = tid
            st.rerun()

def review_editor(trades):
    st.html('<div class="tn-section"><span class="tn-pill">🧠 Review</span><h2>Trade details &amp; reflection</h2>'
            '<p>Session, stop loss, take profit, setup rating, emotions and notes for one trade.</p></div>')
    labels = {int(t.id): f"{t.date or 'Undated'} · {t.symbol or 'No symbol'} · {t.side or '—'} · #{int(t.id)}"
              for t in trades.itertuples(index=False)}
    ids = list(labels)
    pre = st.session_state.pop("review_trade", None)
    if pre in ids:
        st.session_state.review_pick = pre
    tid = st.selectbox("Trade to review", ids, format_func=labels.__getitem__, key="review_pick")
    if tid is None:
        return
    t = trades[trades["id"] == tid].iloc[0].to_dict()
    with st.form(f"review_{tid}"):
        vals = review_fields(f"rv{tid}", t)
        if st.form_submit_button("💾 Save review", type="primary"):
            q(f"UPDATE trades SET {','.join(n + '=?' for n in REVIEW_NAMES)} WHERE id=?",
              tuple(vals[n] for n in REVIEW_NAMES) + (tid,))
            st.toast("Review saved.", icon="✅")
            st.rerun()


# ---------- dashboard presentation ----------
DASHBOARD_CSS = """
<style>
.st-key-tn_dashboard { --tn-panel:#fff; --tn-line:#e7e5ef; --tn-text:#16151d; --tn-muted:#6b6880;
  --tn-accent:#7c5cf5; --tn-pos:#16a36a; --tn-neg:#e5484d; color: var(--tn-text); }
.stApp:has(.st-key-tn_dashboard) .st-key-nav_dashboard button { background: #f1edff !important; color: #7c5cf5 !important; }
.st-key-tn_dashboard :is(.tn-kpi, .tn-panel, .st-key-tn_curve, .st-key-tn_strategy, .st-key-tn_empty, .st-key-tn_calendar) {
  border: 1px solid var(--tn-line); border-radius: 14px; background: var(--tn-panel); box-sizing: border-box;
  box-shadow: 0 10px 30px rgba(30,20,80,.06); }
.st-key-tn_dashboard h1, .st-key-tn_dashboard h2, .st-key-tn_dashboard p { margin: 0; padding: 0; }
.st-key-tn_dashboard .tn-hero { display: grid; grid-template-columns: minmax(0,1fr) auto; align-items: end; gap: 1.2rem; padding: .4rem 0 .6rem; }
.st-key-tn_dashboard .tn-icon { width: 2.4rem; height: 2.4rem; border-radius: 10px; display: grid; place-items: center;
  background: #efeaff; color: var(--tn-accent); font-size: 1.2rem; margin-bottom: .6rem; }
.st-key-tn_dashboard .tn-eyebrow, .st-key-tn_dashboard .tn-label { color: var(--tn-muted); text-transform: uppercase;
  font-size: .68rem; font-weight: 700; letter-spacing: .08em; line-height: 1.35; }
.st-key-tn_dashboard .tn-eyebrow { color: var(--tn-accent); }
.st-key-tn_dashboard .tn-hero h1 { color: var(--tn-text); font-size: clamp(2rem,3.6vw,2.7rem); line-height: 1.08; letter-spacing: -.035em; margin: .35rem 0 .45rem; }
.st-key-tn_dashboard :is(.tn-lead, .tn-meta) { color: var(--tn-muted); }
.st-key-tn_dashboard .tn-lead { font-size: 1.02rem; font-weight: 600; color: #2d2b3a; }
.st-key-tn_dashboard .tn-period { display: inline-flex; gap: .5rem; align-items: center; padding: .4rem .9rem; border-radius: 8px;
  border: 1px solid #d9cffd; color: var(--tn-accent); background: #fff; font-size: .82rem; font-weight: 600; font-variant-numeric: tabular-nums; }
.st-key-tn_dashboard .tn-period .tn-label { color: var(--tn-muted); }
.st-key-tn_dashboard .tn-kpi-wrap { container-type: inline-size; }
.st-key-tn_dashboard .tn-kpis { display: grid; grid-template-columns: 1.36fr repeat(4, minmax(0,1fr)); gap: .75rem; }
.st-key-tn_dashboard .tn-kpi { padding: .95rem 1rem .9rem; min-width: 0; }
.st-key-tn_dashboard .tn-kpi-main { border-left: 4px solid var(--tn-accent); }
.st-key-tn_dashboard .tn-kpi-value { margin: .35rem 0 .25rem; color: var(--tn-text); font-size: clamp(1.4rem,2vw,1.85rem);
  font-weight: 700; letter-spacing: -.03em; line-height: 1.1; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.st-key-tn_dashboard .tn-kpi-main .tn-kpi-value { font-size: clamp(1.7rem,2.7vw,2.3rem); }
.st-key-tn_dashboard .tn-kpi-pair .tn-kpi-value { font-size: clamp(1rem,1.2vw,1.25rem); }
.st-key-tn_dashboard .tn-positive { color: var(--tn-pos) !important; }
.st-key-tn_dashboard .tn-negative { color: var(--tn-neg) !important; }
.st-key-tn_dashboard .tn-meta { font-size: .76rem; line-height: 1.4; }
.st-key-tn_dashboard :is(.tn-panel, .st-key-tn_curve, .st-key-tn_strategy, .st-key-tn_calendar) { padding: 1rem 1.1rem; }
.st-key-tn_dashboard .tn-heading h2 { color: var(--tn-text); font-size: 1.05rem; font-weight: 700; letter-spacing: -.01em; }
.st-key-tn_dashboard .tn-heading > .tn-meta { margin-top: .3rem; }
.st-key-tn_dashboard .st-key-tn_empty { padding: 1.4rem 1.3rem; }
.st-key-tn_dashboard .tn-empty h2 { margin: .35rem 0 .45rem; font-size: 1.35rem; }
.st-key-tn_dashboard .st-key-tn_open_journal button { background: #7c5cf5 !important; color: #fff !important; border-radius: 999px !important; border: 0 !important; }
.st-key-tn_dashboard .tn-table-scroll { overflow-x: auto; margin-top: .65rem; }
.st-key-tn_dashboard .tn-table { width: 100%; min-width: 29rem; border-collapse: collapse; font-size: .85rem; color: var(--tn-text); font-variant-numeric: tabular-nums; }
.st-key-tn_dashboard .tn-table :is(th, td) { padding: .55rem .6rem; border-bottom: 1px solid var(--tn-line); text-align: left; }
.st-key-tn_dashboard .tn-table th { font-size: .68rem; text-transform: uppercase; letter-spacing: .07em; color: var(--tn-muted); }
.st-key-tn_dashboard .tn-table :is(th, td):first-child { padding-left: 0; white-space: nowrap; }
.st-key-tn_dashboard .tn-table :is(th, td):last-child { text-align: right; padding-right: 0; white-space: nowrap; }
.st-key-tn_dashboard .tn-table tbody tr:last-child td { border-bottom: 0; }
.st-key-tn_dashboard .tn-symbol { font-weight: 700; overflow-wrap: anywhere; }
.st-key-tn_dashboard .tn-side { display: inline-block; padding: .12rem .45rem; border-radius: .3rem; background: #e3f5ec; color: #16a36a; font-size: .68rem; font-weight: 700; }
.st-key-tn_dashboard .tn-short { background: #fde8e8; color: #e5484d; }
.st-key-tn_dashboard .tn-table .tn-muted { color: var(--tn-muted); overflow-wrap: anywhere; }
.st-key-tn_dashboard .tn-mobile-strategy { display: none; }
.st-key-tn_dashboard .tn-table .tn-result { font-weight: 700; }
/* reference hero + showcase */
.st-key-tn_dashboard .tn-feature h1 { font-size: 2.1rem; margin: .9rem 0 1.3rem; letter-spacing: -.02em; }
.st-key-tn_dashboard .tn-feature .tn-lead { font-size: 1.12rem; font-weight: 700; color: #222; line-height: 1.4; margin-bottom: 1.3rem; }
.st-key-tn_dashboard .tn-feature ul { list-style: none; padding: 0; margin: 0 0 1.6rem; }
.st-key-tn_dashboard .tn-feature li { color: #3d3b4a; font-size: 1rem; margin: 0 0 1.05rem; padding-left: 1rem; position: relative; }
.st-key-tn_dashboard .tn-feature li::before { content: ""; position: absolute; left: 0; top: .45rem; width: 6px; height: 6px; border-radius: 50%; background: #8b5cf6; }
.st-key-tn_dashboard .tn-feature a { color: #7c5cf5; font-weight: 600; text-decoration: none; font-size: 1.02rem; }
.st-key-tn_dashboard .tn-cal-icon { width: 2.2rem; height: 2.2rem; color: #8b5cf6; }
.st-key-tn_showcase { background: #f3f1fb; border-radius: 16px; padding: 1.2rem 1.4rem; }
.st-key-tn_showcase .st-key-tn_calendar { box-shadow: 0 6px 22px rgba(30,20,80,.10); }
.st-key-tn_showcase [data-testid="stSelectbox"] label p { font-size: .72rem; color: #6b6880; }
.tn-card, .st-key-tn_snapshot { background: #fff; border-radius: 10px; box-shadow: 0 8px 26px rgba(30,20,80,.12); padding: .7rem .8rem; font-size: .66rem; color: #2a2935; }
.st-key-tn_snapshot { margin-bottom: .2rem; }
.tn-card h3, .tn-h3 { font-size: .78rem !important; font-weight: 600 !important; margin: 0 0 .5rem !important; padding: 0 !important; color: #16151d; }
.tn-cap2 { font-size: .6rem !important; color: #8a879a !important; margin: 0 !important; }
.tn-net { font-size: 1.15rem; font-weight: 600; color: #16151d; }
.tn-net.tn-positive { color: #16a36a; } .tn-net.tn-negative { color: #e5484d; }
.tn-cap { font-size: .55rem; color: #9a97ab; margin: .55rem 0 .2rem; }
.tn-trio { display: grid; grid-template-columns: repeat(3,1fr); margin-top: .5rem; }
.tn-trio b { display: block; font-weight: 600; } .tn-trio span { font-size: .52rem; color: #9a97ab; text-transform: uppercase; }
.tn-dl { display: flex; justify-content: space-between; gap: .5rem; padding: .2rem 0; }
.tn-dl span { color: #3d3b4a; } .tn-dl b { font-weight: 500; text-align: right; } .tn-dl small { font-size: .58rem; color: #6b6880; }
.tn-dl b.tn-positive { color: #16a36a; } .tn-dl b.tn-negative { color: #e5484d; }
.tn-rgrid { display: grid; grid-template-columns: 1fr 1fr; gap: .55rem .9rem; margin-bottom: .55rem; }
.tn-two { display: grid; grid-template-columns: 1fr 1fr; gap: .6rem; }
.tn-q { font-size: .58rem; color: #6b6880; margin-bottom: .25rem; }
.tn-box { border: 1px solid #ebe9f2; border-radius: 4px; padding: .3rem .45rem; color: #3d3b4a; min-height: 1rem; }
.tn-chip { display: inline-block; padding: .15rem .45rem; margin: 0 .25rem .2rem 0; border-radius: 4px; background: #f2f1f6; color: #3d3b4a; font-size: .58rem; }
.tn-chip.on { background: #7c5cf5; color: #fff; }
/* P&L calendar */
.st-key-tn_dashboard .tn-cal { display: grid; grid-template-columns: repeat(7, minmax(0,1fr)); gap: .45rem; margin-top: .7rem; }
.st-key-tn_dashboard .tn-dow { text-align: center; color: var(--tn-muted); font-size: .75rem; font-weight: 600; padding-bottom: .1rem; }
.st-key-tn_dashboard .tn-day { min-height: 4.6rem; border-radius: 8px; background: #f4f3f8; padding: .35rem .5rem; display: flex;
  flex-direction: column; justify-content: space-between; font-size: .72rem; color: #4b4860; font-variant-numeric: tabular-nums; }
.st-key-tn_dashboard .tn-day .tn-dnum { text-align: right; font-weight: 600; color: #6b6880; }
.st-key-tn_dashboard .tn-day.tn-out { background: transparent; opacity: .45; }
.st-key-tn_dashboard .tn-day.tn-win { background: #dcf3e8; }
.st-key-tn_dashboard .tn-day.tn-loss { background: #fde4e4; }
.st-key-tn_dashboard .tn-day b { display: block; font-size: .86rem; color: var(--tn-text); font-weight: 600; }
@container (max-width: 850px) { .st-key-tn_dashboard .tn-kpis { grid-template-columns: repeat(4,minmax(0,1fr)); } .st-key-tn_dashboard .tn-kpi-main { grid-column: 1 / -1; } }
@container (max-width: 560px) { .st-key-tn_dashboard .tn-kpis { grid-template-columns: repeat(2,minmax(0,1fr)); } }
@media (max-width: 640px) {
  .st-key-tn_dashboard .tn-hero { grid-template-columns: minmax(0,1fr); }
  .st-key-tn_dashboard .tn-table { min-width: 0; }
  .st-key-tn_dashboard .tn-table :is(th, td):nth-child(4) { display: none; }
  .st-key-tn_dashboard .tn-mobile-strategy { display: block; font-size: .7rem; font-weight: 400; }
  .st-key-tn_dashboard .tn-day { min-height: 3rem; font-size: .6rem; } .st-key-tn_dashboard .tn-day b { font-size: .65rem; }
}
</style>
"""

CHART_POSITIVE = "#16a36a"
CHART_NEGATIVE = "#e5484d"
CHART_NEUTRAL = "#9a97ab"
CHART_TICK = "abs(datum.value) >= 1000 ? format(datum.value, '~s') : format(datum.value, ',.2~f')"


def diary_date(value):
    return str(value) if pd.notna(value) and str(value).strip() else "Undated"


def display_text(value, fallback):
    return str(value).strip() if pd.notna(value) and str(value).strip() else fallback


def pnl_text(value):
    sign = "+" if value > 0 else "−" if value < 0 else ""
    return f"{sign}{abs(value):,.2f}"


def pnl_class(value):
    return "tn-positive" if value > 0 else "tn-negative" if value < 0 else ""


def dashboard_kpis(closed):
    count = len(closed)
    wins = closed.loc[closed["pnl"] > 0, "pnl"] if count else pd.Series(dtype=float)
    losses = closed.loc[closed["pnl"] < 0, "pnl"] if count else pd.Series(dtype=float)
    net = round(closed["pnl"].sum(), 2) if count else 0
    gross_wins = wins.sum()
    factor = f"{gross_wins / abs(losses.sum()):,.2f}×" if len(losses) else "∞" if len(wins) else "—"
    win_rate = f"{len(wins) / count:.1%}" if count else "—"
    pair = (
        f'<span class="tn-positive">{pnl_text(wins.mean()) if len(wins) else "—"}</span>'
        f' <span aria-hidden="true">/</span> '
        f'<span class="tn-negative">{pnl_text(losses.mean()) if len(losses) else "—"}</span>'
        if count else "—"
    )
    metrics = [
        ("Realized net P&amp;L", pnl_text(net) if count else "—", "After fees · closed trades only", "tn-kpi-main", pnl_class(net)),
        ("Closed trades", f"{count:,}", "Trades in this summary", "", ""),
        ("Win rate", win_rate, f"{len(wins):,} / {count:,} closed trades" if count else "Wins / closed trades", "", ""),
        ("Profit factor", factor, "Gross wins / absolute losses", "", ""),
        ("Avg win / loss", pair, "Per winning / losing trade", "tn-kpi-pair", ""),
    ]
    cards = "".join(f"""<div class="tn-kpi {card}">
        <div class="tn-label">{label}</div>
        <div class="tn-kpi-value {color}">{value}</div>
        <div class="tn-meta">{note}</div></div>""" for label, value, note, card, color in metrics)
    st.html(f'<div class="tn-kpi-wrap"><section class="tn-kpis" aria-label="Performance summary">{cards}</section></div>')


def chart_style(chart, height):
    return (
        chart.properties(background="transparent", height=height, padding={"top": 10, "right": 10, "bottom": 0, "left": 2})
        .configure_view(stroke=None)
        .configure_axis(
            labelColor="#6b6880", titleColor="#6b6880", labelFontSize=11, titleFontSize=11,
            titleFontWeight="normal", titlePadding=9, labelPadding=6, domain=False, ticks=False,
            gridColor="#ecebf2", gridOpacity=1,
        )
    )


def realized_curve(closed):
    points = pd.DataFrame({
        "sequence": range(1, len(closed) + 1),
        "diary": closed["date"].map(diary_date).tolist(),
        "symbol": closed["symbol"].map(lambda value: display_text(value, "—")).tolist(),
        "trade_pnl": closed["pnl"].tolist(),
        "running": closed["pnl"].cumsum().round(2).tolist(),
    })
    path = pd.concat([pd.DataFrame({"sequence": [0], "running": [0.0]}), points[["sequence", "running"]]], ignore_index=True)
    x = alt.X("sequence:Q", title="Closed trade sequence", scale=alt.Scale(domain=[0, len(points)], nice=False),
              axis=alt.Axis(format="d", tickCount=6, tickMinStep=1, grid=False))
    y = alt.Y("running:Q", title=None, scale=alt.Scale(zero=True), axis=alt.Axis(tickCount=5, labelExpr=CHART_TICK))
    base = alt.Chart(path).encode(x=x, y=y)
    fill = alt.Gradient(gradient="linear", x1=0, y1=0, x2=0, y2=1, stops=[
        alt.GradientStop(offset=0, color="#b7a6fb"), alt.GradientStop(offset=1, color="#ffffff"),
    ])
    area = base.mark_area(color=fill, opacity=.62, clip=True).encode(y2=alt.datum(0))
    zero = alt.Chart(pd.DataFrame({"zero": [0]})).mark_rule(color="#b9b6c8", strokeDash=[4, 4]).encode(y="zero:Q")
    line = base.mark_line(color="#7c5cf5", strokeWidth=2.5, clip=True)
    hover = alt.selection_point(name="nearest_trade", fields=["sequence"], nearest=True,
                                on="pointerover", clear="pointerout", empty=False)
    trades = alt.Chart(points).encode(x=x, y=y)
    highlight = trades.mark_circle(size=64, color="#7c5cf5", stroke="#ffffff", strokeWidth=1.5).encode(
        opacity=alt.condition(hover, alt.value(1), alt.value(0)),
    )
    guide = alt.Chart(points).mark_rule(color="#a78bfa", strokeDash=[3, 3]).encode(x=x).transform_filter(hover)
    tooltip = [alt.Tooltip("diary:N", title="Diary date"), alt.Tooltip("symbol:N", title="Symbol"),
               alt.Tooltip("sequence:Q", title="Closed trade #", format="d"),
               alt.Tooltip("trade_pnl:Q", title="Trade net P&L", format="+,.2f"),
               alt.Tooltip("running:Q", title="Cumulative realized net P&L", format="+,.2f")]
    # A nearest-point overlay makes the trade details usable without hitting the line exactly.
    targets = trades.mark_point(opacity=0).encode(tooltip=tooltip).add_params(hover)
    return chart_style(area + zero + line + guide + highlight + targets, 220)


def strategy_chart(closed):
    strategies = closed["strategy"].map(lambda value: display_text(value, "Unassigned"))
    grouped = (closed.assign(strategy_label=strategies).groupby("strategy_label", as_index=False)
               .agg(net=("pnl", "sum"), count=("pnl", "size")))
    grouped["net"] = grouped["net"].round(2)
    grouped["magnitude"] = grouped["net"].abs()
    shown = grouped.sort_values(["magnitude", "strategy_label"], ascending=[False, True]).head(6)
    shown = shown.sort_values(["net", "strategy_label"], ascending=[False, True]).copy()
    shown["sign"] = shown["net"].map(lambda value: "Gain" if value > 0 else "Loss" if value < 0 else "Flat")
    shown["detail"] = shown["net"].map(pnl_text)
    base = alt.Chart(shown).encode(
        x=alt.X("net:Q", title="Realized net P&L", scale=alt.Scale(zero=True), axis=alt.Axis(tickCount=4, labelExpr=CHART_TICK)),
        y=alt.Y("strategy_label:N", title=None, sort=shown["strategy_label"].tolist(), axis=alt.Axis(labelLimit=100, grid=False)),
        tooltip=[alt.Tooltip("strategy_label:N", title="Strategy"), alt.Tooltip("detail:N", title="Realized net P&L"),
                 alt.Tooltip("count:Q", title="Closed trades", format="d")],
    )
    zero = alt.Chart(pd.DataFrame({"zero": [0]})).mark_rule(color="#b9b6c8").encode(x="zero:Q")
    bars = base.mark_bar(height=13, cornerRadius=3, aria=True).encode(
        color=alt.Color("sign:N", scale=alt.Scale(domain=["Gain", "Loss", "Flat"],
                                                  range=[CHART_POSITIVE, CHART_NEGATIVE, CHART_NEUTRAL]), legend=None),
    )
    flat = base.mark_circle(size=44, color=CHART_NEUTRAL).encode(
        opacity=alt.condition(alt.datum.net == 0, alt.value(1), alt.value(0)),
    )
    return chart_style(zero + bars + flat, 220), len(grouped)


def recent_closes(closed):
    rows = []
    for trade in closed.tail(5).iloc[::-1].itertuples():
        day = escape(diary_date(trade.date))
        symbol = escape(display_text(trade.symbol, "—"))
        side = display_text(trade.side, "—")
        side_class = "tn-short" if side == "SHORT" else ""
        strategy = escape(display_text(trade.strategy, "Unassigned"))
        rows.append(f"""<tr>
            <td class="tn-muted">{day}</td>
            <td class="tn-symbol">{symbol}<span class="tn-mobile-strategy tn-muted">{strategy}</span></td>
            <td><span class="tn-side {side_class}">{escape(side)}</span></td>
            <td class="tn-muted">{strategy}</td>
            <td class="tn-result {pnl_class(trade.pnl)}">{pnl_text(trade.pnl)}</td>
        </tr>""")
    st.html(f"""<section class="tn-panel" aria-labelledby="tn-recent">
      <div class="tn-heading"><h2 id="tn-recent">Recent closed trades</h2><p class="tn-meta">Latest {len(rows)} in diary order</p></div>
      <div class="tn-table-scroll"><table class="tn-table" aria-labelledby="tn-recent"><thead><tr>
        <th scope="col">Diary date</th><th scope="col">Symbol</th><th scope="col">Side</th>
        <th scope="col">Strategy</th><th scope="col">Net P&amp;L</th>
      </tr></thead><tbody>{''.join(rows)}</tbody></table></div></section>""")


def pnl_calendar(closed):
    days = pd.to_datetime(closed["date"], errors="coerce")
    data = closed.assign(day=days.dt.date).dropna(subset=["day"])
    with st.container(key="tn_calendar"):
        if data.empty:
            st.html("<div class='tn-heading'><h2>P&amp;L calendar</h2><p class='tn-meta'>Add dates to closed trades to see them here.</p></div>")
            return
        months = sorted({(d.year, d.month) for d in data["day"]}, reverse=True)
        head, pick = st.columns([3, 1])
        head.html("<div class='tn-heading'><h2>P&amp;L calendar</h2><p class='tn-meta'>Daily realized net P&amp;L and trade count</p></div>")
        year, month = pick.selectbox("Month", months, format_func=lambda m: datetime.date(m[0], m[1], 1).strftime("%B %Y"),
                                     key="tn_cal_month", label_visibility="collapsed")
        daily = data.groupby("day")["pnl"].agg(["sum", "size"])
        first = datetime.date(year, month, 1)
        start = first - datetime.timedelta(days=first.weekday())
        cells = [f"<div class='tn-dow'>{d}</div>" for d in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")]
        day = start
        while day.month == month or day < first or day.weekday() != 0:
            cls, body = "tn-day", ""
            if day.month != month:
                cls += " tn-out"
            if day in daily.index and day.month == month:
                net, n = daily.loc[day, "sum"], int(daily.loc[day, "size"])
                cls += " tn-win" if net > 0 else " tn-loss" if net < 0 else ""
                body = f"<span>{n} trade{'s' if n != 1 else ''}<b>{pnl_text(net)}</b></span>"
            cells.append(f"<div class='{cls}'><div class='tn-dnum'>{day.day}</div>{body}</div>")
            day += datetime.timedelta(days=1)
        st.html(f"<div class='tn-cal'>{''.join(cells)}</div>")


def open_journal():
    st.session_state.view = ("trades", None)


def render_dashboard(df):
    closed = df.dropna(subset=["pnl"]) if not df.empty else df
    dated = closed["date"].dropna().astype(str)
    dated = dated[dated.str.strip() != ""]
    if dated.empty:
        period = "No closed trades yet" if closed.empty else "Closed trades undated"
    else:
        first, last = dated.iloc[0], dated.iloc[-1]
        period = first if first == last else f"{first} → {last}"
    with st.container(key="tn_dashboard"):
        st.html(DASHBOARD_CSS)
        intro, show = st.columns([1, 1.75], gap="large")
        intro.html(f"""<section class="tn-feature" aria-labelledby="tn-title">
          <svg class="tn-cal-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
            <rect x="3" y="4.5" width="17" height="16" rx="3"/><path d="M3 9h17M8 2.5v4M15 2.5v4"/><path d="M7 13h1M11 13h1M7 16.5h1"/>
            <path d="M14 20l1-3.5 5-5 2.5 2.5-5 5z" fill="#fff"/></svg>
          <h1 id="tn-title">Journal</h1>
          <p class="tn-lead">Automatically journal every trade, so you can focus on trading instead of logging.</p>
          <ul><li>Every trade captured in one place</li><li>Review entries, exits and execution</li>
            <li>Add notes, screenshots and emotions</li><li>Learn from every trade you take</li></ul>
          <a href="?nav=journal" target="_self">Learn More ⟶</a>
          <p class="tn-meta" style="margin-top:1.4rem">Period · {escape(period)}</p></section>""")
        if not closed.empty:
            with show:
                trade_showcase(closed)
        dashboard_kpis(closed)
        if closed.empty:
            guide = ("Enter an exit price for an open trade to include it in your performance summary."
                     if not df.empty and df["exit"].isna().any()
                     else "Add a trade with entry, quantity and exit price to see your realized results here.")
            with st.container(key="tn_empty"):
                st.html(f"""<div class="tn-heading tn-empty">
                  <p class="tn-label">Getting started</p><h2>No closed trades to show</h2>
                  <p class="tn-lead">{guide}</p><p class="tn-meta">Open trades stay in the journal and are excluded from this dashboard.</p>
                </div>""")
                st.button("Open Trade Journal", key="tn_open_journal", on_click=open_journal)
            return
        curve_col, strategy_col = st.columns([1.7, 1], gap="medium")
        with curve_col, st.container(key="tn_curve"):
            st.html("""<div class="tn-heading"><h2>Cumulative realized net P&amp;L</h2>
                   <p class="tn-meta">Starts at zero · ordered by diary date, then trade ID</p></div>""")
            st.altair_chart(realized_curve(closed), width="stretch", theme=None)
        with strategy_col, st.container(key="tn_strategy"):
            chart, count = strategy_chart(closed)
            detail = "Net P&amp;L after fees" if count <= 6 else f"Top 6 by absolute net P&amp;L · {count:,} strategies total"
            st.html(f"<div class='tn-heading'><h2>P&amp;L by strategy</h2><p class='tn-meta'>{detail}</p></div>")
            st.altair_chart(chart, width="stretch", theme=None)
        recent_closes(closed)


# ---------- sidebar ----------
if "view" not in st.session_state:
    st.session_state.view = ("dashboard", None)
_nav = st.query_params.get("nav")
if _nav:
    del st.query_params["nav"]
    if _nav == "journal":
        st.session_state.view = ("trades", None)
    elif _nav == "newpage":
        new_page()
    elif _nav == "plan" and nav_tree():
        st.session_state.view = ("page", nav_tree()[0][0])
    else:
        st.session_state.view = ("dashboard", None)

with st.sidebar:
    st.markdown("### 📈 TradeNotion")
    st.caption("WORKSPACE")
    if st.button("📊 Dashboard", key="nav_dashboard", width="stretch"):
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
    render_dashboard(trades_df())

# ---------- trade journal ----------
elif view == "trades":
    st.title("📒 Trade Journal")
    with st.expander("➕ Add trade", expanded=True):
        add_version = st.session_state.get("add_trade_version", 0)
        with st.form(f"add_{add_version}"):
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
            review = review_fields(f"add{add_version}")
            uploads = st.file_uploader("📸 Screenshots (optional, drop several)", help=SCREENSHOT_HELP,
                                       max_upload_size=SCREENSHOT_MB, accept_multiple_files=True,
                                       type=["png", "jpg", "jpeg", "webp"])
            if st.form_submit_button("Add trade"):
                if not sym or qty <= 0:
                    st.error("Symbol and qty are required.")
                else:
                    screenshots, errors = validate_many(uploads)
                    for e in errors:
                        st.error(e)
                    if not errors:
                        try: exv = float(ex) if ex.strip() else None
                        except ValueError: exv = None
                        create_trade((date.isoformat(), sym.upper(), side, qty, entry, exv, fees, strat, tags, notes)
                                     + tuple(review[n] for n in REVIEW_NAMES), screenshots)
                        st.toast(f"Trade added{f' with {len(screenshots)} screenshot(s)' if screenshots else ''}.", icon="✅")
                        st.session_state.add_trade_version = add_version + 1
                        st.rerun()

    c = st.columns(2)
    fs, ft = c[0].text_input("Filter symbol"), c[1].text_input("Filter tag")
    all_trades = trades_df()
    df = all_trades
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
                "session": st.column_config.SelectboxColumn("session", options=SESSIONS),
                "followed_plan": st.column_config.SelectboxColumn("followed plan", options=YES_NO),
                "setup_rating": st.column_config.SelectboxColumn("setup rating", options=SETUP_RATINGS),
                "execution_quality": st.column_config.SelectboxColumn("execution", options=EXECUTION),
                "trade_management": st.column_config.SelectboxColumn("management", options=MANAGEMENT),
                "entry_emotion": st.column_config.SelectboxColumn("entry emotion", options=EMOTIONS),
                "exit_emotion": st.column_config.SelectboxColumn("exit emotion", options=EMOTIONS),
                "stop_loss": st.column_config.NumberColumn("stop loss", format="%.5f"),
                "take_profit": st.column_config.NumberColumn("take profit", format="%.5f"),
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
                vals += tuple(None if _blank(r.get(n)) else (float(r[n]) if n in ("stop_loss", "take_profit") else str(r[n]))
                              for n in REVIEW_NAMES)
                if pd.notna(r["id"]):
                    q(f"UPDATE trades SET {','.join(n + '=?' for n in BASE_NAMES + REVIEW_NAMES)} WHERE id=?",
                      vals + (int(r["id"]),))
                elif r["symbol"]:
                    q(INSERT_TRADE, vals)
            st.success("Saved"); st.rerun()
    if not all_trades.empty:
        review_editor(all_trades.sort_values(["date", "id"], ascending=False))
    trade_screenshots(all_trades.sort_values(["date", "id"], ascending=False))

# ---------- page ----------
elif view == "page":
    p = query("SELECT * FROM pages WHERE id=?", (arg,), one=True)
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
