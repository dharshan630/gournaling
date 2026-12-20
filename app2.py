"""TradeNotion (Streamlit) - Notion-style trading workspace.
Run:  pip install streamlit pandas  &&  streamlit run streamlit_app.py
"""
import datetime
import sqlite3
from html import escape

import altair as alt  # Installed by Streamlit.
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


# ---------- dashboard presentation ----------
DASHBOARD_CSS = """
<style>
.st-key-tn_dashboard {
    --tn-panel: #111b2b;
    --tn-line: #29374d;
    --tn-text: #edf3fc;
    --tn-muted: #aab9cf;
    --tn-accent: #9cb5fd;
    --tn-pos: #65e0bd;
    --tn-neg: #ffa5a8;
    color: var(--tn-text);
}
/* Only the dashboard changes the Streamlit shell. Journal and pages keep their theme. */
.stApp:has(.st-key-tn_dashboard) { background: #0b111c; }
.stApp:has(.st-key-tn_dashboard) [data-testid="stHeader"] {
    background: #0b111c;
    color: #c7d4e8;
}
.stApp:has(.st-key-tn_dashboard) :is([aria-controls="stSidebar"] [color], button[kind="elementToolbar"]) {
    color: #c7d4e8;
}
.stApp:has(.st-key-tn_dashboard) [data-testid="stSidebar"] {
    background: #0f1725;
    border-right: 1px solid #263348;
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
}
.st-key-tn_dashboard h1, .st-key-tn_dashboard h2, .st-key-tn_dashboard p { margin: 0; padding: 0; }
.st-key-tn_dashboard .tn-hero {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: end;
    gap: 1.3rem;
    padding: clamp(1.15rem, 3vw, 2rem);
    background: radial-gradient(ellipse at 100% 0%, #223958 0%, transparent 67%),
                linear-gradient(115deg, #131f33, #14243a);
    border-color: #344864;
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
.st-key-tn_dashboard .tn-kpi-main { background: #14263a; border-color: #3b5c71; }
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
