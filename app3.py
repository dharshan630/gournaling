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
INSERT_TRADE = """INSERT INTO trades(date,symbol,side,qty,entry,exit,fees,strategy,tags,notes)
                  VALUES(?,?,?,?,?,?,?,?,?,?)"""
st.set_page_config(page_title="TradeNotion", page_icon="📈", layout="wide")

GLOBAL_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500&display=swap');
:root { --g1:#7c5cff; --g2:#00e0ff; --g3:#ff4fd8; --glass:rgba(255,255,255,.045); --line:rgba(255,255,255,.09); }
html, body, .stApp, [class*="st-"] , button, input, textarea { font-family: 'Inter', system-ui, sans-serif; }
.stApp {
  background: radial-gradient(1200px 600px at 10% -10%, rgba(124,92,255,.22), transparent 60%),
              radial-gradient(900px 500px at 110% 10%, rgba(0,224,255,.14), transparent 60%),
              radial-gradient(700px 500px at 50% 120%, rgba(255,79,216,.10), transparent 60%), #070a12 !important;
  background-attachment: fixed !important;
}
[data-testid="stHeader"] { background: transparent !important; }
[data-testid="stSidebar"] { background: rgba(10,14,26,.72) !important; backdrop-filter: blur(18px);
  border-right: 1px solid var(--line) !important; }
[data-testid="stSidebar"] h3 { background: linear-gradient(90deg,var(--g2),var(--g1),var(--g3));
  -webkit-background-clip: text; background-clip: text; color: transparent !important; font-weight: 800; letter-spacing:-.02em; }
[data-testid="stSidebar"] button { background: var(--glass) !important; border: 1px solid var(--line) !important;
  justify-content: flex-start; border-radius: 12px !important; transition: all .18s ease; }
[data-testid="stSidebar"] button:hover { border-color: rgba(0,224,255,.55) !important; transform: translateX(3px);
  box-shadow: 0 0 18px rgba(0,224,255,.18); }
h1 { font-weight: 800 !important; letter-spacing: -.04em !important;
  background: linear-gradient(90deg,#fff 0%,#c9c2ff 45%,var(--g2) 100%); -webkit-background-clip: text;
  background-clip: text; color: transparent !important; }
.stButton button, .stFormSubmitButton button, .stDownloadButton button {
  border-radius: 12px !important; border: 1px solid var(--line) !important; background: var(--glass) !important;
  transition: transform .15s ease, box-shadow .2s ease, border-color .2s ease; font-weight: 600; }
.stButton button:hover, .stFormSubmitButton button:hover { transform: translateY(-2px);
  border-color: rgba(124,92,255,.7) !important; box-shadow: 0 8px 24px rgba(124,92,255,.25); }
button[kind="primary"], button[kind="primaryFormSubmit"] {
  background: linear-gradient(135deg,var(--g1),var(--g2)) !important; border: 0 !important; color: #fff !important;
  box-shadow: 0 6px 22px rgba(124,92,255,.35); }
[data-testid="stExpander"], [data-testid="stForm"], [data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) {
  border-radius: 18px !important; }
[data-testid="stExpander"] details, [data-testid="stForm"] { background: var(--glass); border: 1px solid var(--line) !important;
  backdrop-filter: blur(14px); border-radius: 18px !important; }
[data-testid="stMetric"] { background: var(--glass); border: 1px solid var(--line); border-radius: 16px; padding: 1rem; }
input, textarea, [data-baseweb="select"] > div { border-radius: 10px !important; }
[data-baseweb="input"], [data-baseweb="textarea"], [data-baseweb="select"] > div { background: rgba(255,255,255,.03) !important; }
[data-baseweb="input"]:focus-within, [data-baseweb="textarea"]:focus-within { box-shadow: 0 0 0 2px rgba(0,224,255,.35) !important; }
.stTabs [data-baseweb="tab-list"] { gap: .4rem; background: var(--glass); padding: .3rem; border-radius: 14px; border: 1px solid var(--line); width: fit-content; }
.stTabs [data-baseweb="tab"] { border-radius: 10px; padding: .35rem 1rem; height: auto; }
.stTabs [aria-selected="true"] { background: linear-gradient(135deg,rgba(124,92,255,.5),rgba(0,224,255,.3)); }
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] { display: none; }
[data-testid="stDataFrame"], [data-testid="stDataEditor"] { border: 1px solid var(--line); border-radius: 14px; overflow: hidden; }
/* Drop zone */
[data-testid="stFileUploaderDropzone"] { border: 2px dashed rgba(0,224,255,.45) !important; border-radius: 18px !important;
  background: linear-gradient(135deg,rgba(124,92,255,.10),rgba(0,224,255,.06)) !important; padding: 1.6rem !important;
  transition: all .2s ease; }
[data-testid="stFileUploaderDropzone"]:hover { border-color: var(--g3) !important; box-shadow: 0 0 32px rgba(255,79,216,.18) inset, 0 0 24px rgba(124,92,255,.25); }
.st-key-tn_dropzone { background: var(--glass); border: 1px solid var(--line); border-radius: 20px; padding: 1rem 1.2rem; }
/* Gallery cards */
[class*="st-key-tn_thumb_"] { background: rgba(255,255,255,.035) !important; border-radius: 16px !important;
  transition: transform .2s ease, box-shadow .2s ease, border-color .2s ease; }
[class*="st-key-tn_thumb_"]:hover { transform: translateY(-4px); box-shadow: 0 14px 34px rgba(0,0,0,.45), 0 0 0 1px rgba(0,224,255,.4); }
[class*="st-key-tn_thumb_"] img { border-radius: 10px; aspect-ratio: 16/10; object-fit: cover; }
[class*="st-key-tn_thumb_"] input { font-size: .82rem; }
.tn-section { margin: 1.6rem 0 .6rem; }
.tn-section h2 { margin: .4rem 0 .15rem; font-weight: 800; letter-spacing: -.03em; color: #fff; }
.tn-section p { color: #9aa7c2; margin: 0; }
.tn-pill { display: inline-block; padding: .2rem .65rem; border-radius: 999px; font-size: .72rem; font-weight: 700;
  letter-spacing: .08em; text-transform: uppercase; color: #fff;
  background: linear-gradient(90deg,rgba(124,92,255,.6),rgba(0,224,255,.45)); box-shadow: 0 0 16px rgba(0,224,255,.25); }
::-webkit-scrollbar { width: 10px; height: 10px; } ::-webkit-scrollbar-thumb { background: rgba(124,92,255,.35); border-radius: 8px; }
</style>
"""
st.html(GLOBAL_CSS)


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


# ---------- dashboard presentation ----------
DASHBOARD_CSS = """
<style>
.st-key-tn_dashboard {
    --tn-panel: rgba(255,255,255,.04);
    --tn-line: rgba(255,255,255,.09);
    --tn-text: #edf3fc;
    --tn-muted: #aab9cf;
    --tn-accent: #9cb5fd;
    --tn-pos: #65e0bd;
    --tn-neg: #ffa5a8;
    color: var(--tn-text);
}
/* Only the dashboard changes the Streamlit shell. Journal and pages keep their theme. */

.stApp:has(.st-key-tn_dashboard) [data-testid="stHeader"] {
    background: transparent;
    color: #c7d4e8;
}
.stApp:has(.st-key-tn_dashboard) :is([aria-controls="stSidebar"] [color], button[kind="elementToolbar"]) {
    color: #c7d4e8;
}
.stApp:has(.st-key-tn_dashboard) [data-testid="stSidebar"] {
    border-right: 1px solid rgba(255,255,255,.09);
    color: #e6eefb;
}
.stApp:has(.st-key-tn_dashboard) [data-testid="stSidebar"] :is(h3, button) { color: #e6eefb; }
.stApp:has(.st-key-tn_dashboard) [data-testid="stSidebar"] small { color: #aab9cf; }
.stApp:has(.st-key-tn_dashboard) [data-testid="stSidebar"] button {
    background: #141e30;
    border-color: #2d3b52;
}
.stApp:has(.st-key-tn_dashboard) [data-testid="stSidebar"] button:hover {
    background: #223351;
    border-color: #6683be;
}
.stApp:has(.st-key-tn_dashboard) .st-key-nav_dashboard button {
    background: #1c2d4a;
    border-color: #4a618c;
}
.st-key-tn_dashboard :is(.tn-hero, .tn-kpi, .tn-panel, .st-key-tn_curve, .st-key-tn_strategy, .st-key-tn_empty) {
    border: 1px solid var(--tn-line);
    border-radius: 15px;
    background: var(--tn-panel);
    box-sizing: border-box;
    backdrop-filter: blur(14px);
    transition: transform .2s ease, box-shadow .2s ease, border-color .2s ease;
}
.st-key-tn_dashboard .tn-kpi:hover { transform: translateY(-3px); border-color: rgba(0,224,255,.45);
    box-shadow: 0 10px 30px rgba(0,0,0,.35), 0 0 22px rgba(124,92,255,.18); }
.st-key-tn_dashboard h1, .st-key-tn_dashboard h2, .st-key-tn_dashboard p { margin: 0; padding: 0; }
.st-key-tn_dashboard .tn-hero {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: end;
    gap: 1.3rem;
    padding: clamp(1.15rem, 3vw, 2rem);
    background: radial-gradient(ellipse at 100% 0%, rgba(0,224,255,.25) 0%, transparent 60%),
                radial-gradient(ellipse at 0% 100%, rgba(255,79,216,.18) 0%, transparent 55%),
                linear-gradient(115deg, rgba(124,92,255,.22), rgba(20,30,60,.4));
    border-color: rgba(124,92,255,.45);
    box-shadow: 0 0 40px rgba(124,92,255,.15);
}
.st-key-tn_dashboard .tn-eyebrow, .st-key-tn_dashboard .tn-label {
    color: var(--tn-accent);
    text-transform: uppercase;
    font-size: .69rem;
    font-weight: 750;
    letter-spacing: .12em;
    line-height: 1.35;
}
.st-key-tn_dashboard .tn-eyebrow::before {
    content: '';
    display: inline-block;
    width: .48rem;
    height: .48rem;
    margin-right: .55rem;
    border-radius: 2px;
    background: #a6befd;
    vertical-align: .04em;
}
.st-key-tn_dashboard .tn-hero h1 {
    color: var(--tn-text);
    font-size: clamp(2rem, 4vw, 3.2rem);
    line-height: 1.06;
    letter-spacing: -.045em;
    margin: .5rem 0 .55rem;
}
.st-key-tn_dashboard :is(.tn-lead, .tn-meta) { color: var(--tn-muted); }
.st-key-tn_dashboard .tn-lead { font-size: .95rem; }
.st-key-tn_dashboard .tn-period {
    display: grid;
    gap: .3rem;
    border-left: 1px solid #557094;
    padding: .16rem 0 .16rem 1rem;
    font-variant-numeric: tabular-nums;
    color: var(--tn-text);
    font-size: .85rem;
}
.st-key-tn_dashboard .tn-period .tn-label { color: #c1d0ec; }
.st-key-tn_dashboard .tn-kpi-wrap { container-type: inline-size; }
.st-key-tn_dashboard .tn-kpis {
    display: grid;
    grid-template-columns: 1.36fr repeat(4, minmax(0, 1fr));
    gap: .75rem;
}
.st-key-tn_dashboard .tn-kpi { padding: .9rem .95rem .85rem; min-width: 0; }
.st-key-tn_dashboard .tn-kpi-main { background: linear-gradient(135deg, rgba(101,224,189,.12), rgba(0,224,255,.06)); border-color: rgba(101,224,189,.35); }
.st-key-tn_dashboard .tn-kpi-value {
    margin: .35rem 0 .25rem;
    color: var(--tn-text);
    font-size: clamp(1.45rem, 2vw, 1.95rem);
    font-weight: 720;
    letter-spacing: -.04em;
    line-height: 1.1;
    font-variant-numeric: tabular-nums;
    overflow-wrap: anywhere;
}
.st-key-tn_dashboard .tn-kpi-main .tn-kpi-value { font-size: clamp(1.7rem, 2.7vw, 2.4rem); }
.st-key-tn_dashboard .tn-kpi-pair .tn-kpi-value { font-size: clamp(1rem, 1.2vw, 1.25rem); }
.st-key-tn_dashboard .tn-kpi-pair .tn-kpi-value span { display: inline-block; }
.st-key-tn_dashboard .tn-positive { color: var(--tn-pos); }
.st-key-tn_dashboard .tn-negative { color: var(--tn-neg); }
.st-key-tn_dashboard .tn-meta { font-size: .76rem; line-height: 1.4; }
.st-key-tn_dashboard :is(.tn-panel, .st-key-tn_curve, .st-key-tn_strategy) { padding: 1rem 1.1rem; }
.st-key-tn_dashboard .tn-heading h2 {
    color: var(--tn-text); font-size: 1.12rem; font-weight: 680; letter-spacing: -.015em; line-height: 1.25;
}
.st-key-tn_dashboard .tn-heading > .tn-meta { margin-top: .32rem; }
.st-key-tn_dashboard .st-key-tn_empty { padding: 1.4rem 1.3rem; }
.st-key-tn_dashboard .tn-empty h2 { margin: .35rem 0 .45rem; font-size: 1.35rem; }
.st-key-tn_dashboard .tn-empty .tn-lead { max-width: 60ch; }
.st-key-tn_dashboard .tn-empty .tn-meta { margin-top: .45rem; }
.st-key-tn_dashboard .st-key-tn_open_journal button {
    background: #a7bffc;
    color: #10192b;
    border-color: #a7bffc;
    font-weight: 700;
}
.st-key-tn_dashboard .st-key-tn_open_journal button:hover { background: #c5d5ff; color: #10192b; }
.st-key-tn_dashboard .tn-table-scroll { overflow-x: auto; margin-top: .65rem; }
.st-key-tn_dashboard .tn-table {
    width: 100%; min-width: 29rem; border-collapse: collapse;
    font-size: .85rem; color: var(--tn-text); font-variant-numeric: tabular-nums;
}
.st-key-tn_dashboard .tn-table :is(th, td) {
    padding: .53rem .6rem; border-bottom: 1px solid var(--tn-line); text-align: left;
}
.st-key-tn_dashboard .tn-table th {
    font-size: .69rem; text-transform: uppercase; letter-spacing: .08em; color: var(--tn-muted);
}
.st-key-tn_dashboard .tn-table :is(th, td):first-child { padding-left: 0; white-space: nowrap; }
.st-key-tn_dashboard .tn-table :is(th, td):last-child { text-align: right; padding-right: 0; white-space: nowrap; }
.st-key-tn_dashboard .tn-table tbody tr:last-child td { border-bottom: 0; }
.st-key-tn_dashboard .tn-symbol { font-weight: 720; overflow-wrap: anywhere; }
.st-key-tn_dashboard .tn-side {
    display: inline-block; padding: .12rem .4rem; border-radius: .28rem;
    background: #21304a; color: #d2dfff; font-size: .68rem; font-weight: 700;
}
.st-key-tn_dashboard .tn-short { background: #302945; color: #e2cdfd; }
.st-key-tn_dashboard .tn-table .tn-muted { color: var(--tn-muted); overflow-wrap: anywhere; }
.st-key-tn_dashboard .tn-mobile-strategy { display: none; }
.st-key-tn_dashboard .tn-table .tn-result { font-weight: 700; }
@container (max-width: 850px) {
    .st-key-tn_dashboard .tn-kpis { grid-template-columns: repeat(4, minmax(0, 1fr)); }
    .st-key-tn_dashboard .tn-kpi-main { grid-column: 1 / -1; }
}
@container (max-width: 560px) {
    .st-key-tn_dashboard .tn-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 640px) {
    .st-key-tn_dashboard .tn-hero { grid-template-columns: minmax(0, 1fr); gap: .9rem; }
    .st-key-tn_dashboard .tn-period { border-left: 0; border-top: 1px solid #415779; padding: .65rem 0 0; }
    .st-key-tn_dashboard .tn-table { min-width: 0; }
    .st-key-tn_dashboard .tn-table :is(th, td):nth-child(4) { display: none; }
    .st-key-tn_dashboard .tn-mobile-strategy { display: block; font-size: .7rem; font-weight: 400; }
    .st-key-tn_dashboard .tn-table :is(th, td) { padding-inline: .3rem; }
}
</style>
"""

CHART_POSITIVE = "#65e0bd"
CHART_NEGATIVE = "#ffa5a8"
CHART_NEUTRAL = "#8094b4"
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
            labelColor="#b1bfd4", titleColor="#b1bfd4", labelFontSize=11, titleFontSize=11,
            titleFontWeight="normal", titlePadding=9, labelPadding=6, domain=False, ticks=False,
            gridColor="#26364e", gridOpacity=.75,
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
        alt.GradientStop(offset=0, color="#2a726d"), alt.GradientStop(offset=1, color="#162839"),
    ])
    area = base.mark_area(color=fill, opacity=.62, clip=True).encode(y2=alt.datum(0))
    zero = alt.Chart(pd.DataFrame({"zero": [0]})).mark_rule(color="#697c9a", strokeDash=[4, 4]).encode(y="zero:Q")
    line = base.mark_line(color=CHART_POSITIVE, strokeWidth=2.5, clip=True)
    hover = alt.selection_point(name="nearest_trade", fields=["sequence"], nearest=True,
                                on="pointerover", clear="pointerout", empty=False)
    trades = alt.Chart(points).encode(x=x, y=y)
    highlight = trades.mark_circle(size=64, color=CHART_POSITIVE, stroke="#0e1522", strokeWidth=1.5).encode(
        opacity=alt.condition(hover, alt.value(1), alt.value(0)),
    )
    guide = alt.Chart(points).mark_rule(color="#a3b6d0", strokeDash=[3, 3]).encode(x=x).transform_filter(hover)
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
    zero = alt.Chart(pd.DataFrame({"zero": [0]})).mark_rule(color="#697c9a").encode(x="zero:Q")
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
        st.html(f"""<section class="tn-hero" aria-labelledby="tn-title">
          <div><p class="tn-eyebrow">TradeNotion / Performance</p><h1 id="tn-title">Trading dashboard</h1>
            <p class="tn-lead">Review realized performance from your trade journal.</p></div>
          <div class="tn-period"><span class="tn-label">Closed trade diary dates</span>
            <span>{escape(period)}</span></div>
        </section>""")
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
                        create_trade((date.isoformat(), sym.upper(), side, qty, entry, exv, fees, strat, tags, notes),
                                     screenshots)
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
                    q(INSERT_TRADE, vals)
            st.success("Saved"); st.rerun()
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
