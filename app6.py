import os
from datetime import date, datetime

import pandas as pd
import streamlit as st

DB = "trades.csv"
COLUMNS = [
    "id", "date", "symbol", "direction", "entry", "stop", "target",
    "risk_pct", "size", "rr", "result", "pnl", "setup", "emotion", "notes",
]

st.set_page_config(page_title="EdgeFlo-style Journal", page_icon="", layout="wide")

def load() -> pd.DataFrame:
    if os.path.exists(DB):
        return pd.read_csv(DB)
    return pd.DataFrame(columns=COLUMNS)

def save(df: pd.DataFrame) -> None:
    df.to_csv(DB, index=False)

def position_size(account: float, risk_pct: float, entry: float, stop: float) -> float:
    risk_amount = account * risk_pct / 100
    per_unit = abs(entry - stop)
    return 0.0 if per_unit == 0 else round(risk_amount / per_unit, 4)

df = load()

st.title("Trading Discipline Dashboard")
st.caption("A Streamlit take on the EdgeFlo idea: risk first, then journal, then review.")

with st.sidebar:
    st.header("Account")
    account = st.number_input("Account balance", min_value=0.0, value=10000.0, step=100.0)
    max_risk = st.slider("Max risk per trade (%)", 0.1, 3.0, 1.0, 0.1)
    daily_loss_cap = st.number_input("Daily loss cap (%)", min_value=0.0, value=3.0, step=0.5)

tab_new, tab_journal, tab_review = st.tabs(["New trade", "Journal", "Review"])

# ---------------- New trade ----------------
with tab_new:
    st.subheader("Log a trade with risk built in")
    with st.form("trade_form", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        symbol = c1.text_input("Symbol", "EURUSD")
        direction = c2.selectbox("Direction", ["Long", "Short"])
        trade_date = c3.date_input("Date", date.today())

        c4, c5, c6 = st.columns(3)
        entry = c4.number_input("Entry", min_value=0.0, value=1.1000, format="%.5f")
        stop = c5.number_input("Stop loss", min_value=0.0, value=1.0950, format="%.5f")
        target = c6.number_input("Take profit", min_value=0.0, value=1.1100, format="%.5f")

        risk_pct = st.slider("Risk for this trade (%)", 0.1, 3.0, max_risk, 0.1)
        size = position_size(account, risk_pct, entry, stop)
        risk_amount = account * risk_pct / 100
        reward = abs(target - entry) * size if size else 0.0
        rr = abs(target - entry) / abs(entry - stop) if entry != stop else 0.0

        st.info(
            f"Size: **{size}** units  |  Risk: **{risk_amount:,.2f}**  |  "
            f"Reward at target: **{reward:,.2f}**  |  R:R **1:{rr:.2f}**"
        )

        c7, c8 = st.columns(2)
        setup = c7.text_input("Setup / strategy", "Breakout")
        emotion = c8.selectbox(
            "State before entry", ["Calm", "Confident", "Anxious", "FOMO", "Revenge"]
        )
        notes = st.text_area("Notes", "")

        submitted = st.form_submit_button("Save trade")
        if submitted:
            if risk_pct > max_risk:
                st.error(f"Blocked by guardrail: risk {risk_pct}% is above your {max_risk}% limit.")
            elif emotion in ("FOMO", "Revenge"):
                st.warning("Guardrail flag: this state is on your avoid list. Logged as a rule break.")
                row = {
                    "id": len(df) + 1, "date": trade_date, "symbol": symbol,
                    "direction": direction, "entry": entry, "stop": stop, "target": target,
                    "risk_pct": risk_pct, "size": size, "rr": round(rr, 2),
                    "result": "Open", "pnl": 0.0, "setup": setup,
                    "emotion": emotion, "notes": notes,
                }
                df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
                save(df)
            else:
                row = {
                    "id": len(df) + 1, "date": trade_date, "symbol": symbol,
                    "direction": direction, "entry": entry, "stop": stop, "target": target,
                    "risk_pct": risk_pct, "size": size, "rr": round(rr, 2),
                    "result": "Open", "pnl": 0.0, "setup": setup,
                    "emotion": emotion, "notes": notes,
                }
                df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
                save(df)
                st.success("Trade saved.")

# ---------------- Journal ----------------
with tab_journal:
    st.subheader("Journal")
    if df.empty:
        st.write("No trades yet.")
    else:
        edited = st.data_editor(
            df,
            use_container_width=True,
            num_rows="dynamic",
            column_config={
                "result": st.column_config.SelectboxColumn(
                    "result", options=["Open", "Win", "Loss", "Breakeven"]
                ),
                "pnl": st.column_config.NumberColumn("pnl", format="%.2f"),
            },
        )
        if st.button("Save journal changes"):
            save(edited)
            st.success("Journal updated.")
            df = edited

# ---------------- Review ----------------
with tab_review:
    st.subheader("Performance review")
    closed = df[df["result"].isin(["Win", "Loss", "Breakeven"])].copy()

    if closed.empty:
        st.write("Close some trades to see stats.")
    else:
        closed["pnl"] = pd.to_numeric(closed["pnl"], errors="coerce").fillna(0)
        wins = closed[closed["pnl"] > 0]
        losses = closed[closed["pnl"] < 0]
        win_rate = len(wins) / len(closed) * 100
        avg_win = wins["pnl"].mean() if not wins.empty else 0
        avg_loss = abs(losses["pnl"].mean()) if not losses.empty else 0
        expectancy = (win_rate / 100 * avg_win) - ((1 - win_rate / 100) * avg_loss)

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Trades", len(closed))
        m2.metric("Win rate", f"{win_rate:.1f}%")
        m3.metric("Net P&L", f"{closed['pnl'].sum():,.2f}")
        m4.metric("Expectancy", f"{expectancy:,.2f}")

        closed["date"] = pd.to_datetime(closed["date"])
        equity = closed.sort_values("date").assign(
            equity=closed.sort_values("date")["pnl"].cumsum()
        )
        st.line_chart(equity.set_index("date")["equity"])

        st.markdown("**Rule breaks by state**")
        st.bar_chart(closed["emotion"].value_counts())

        today = pd.Timestamp(date.today())
        today_pnl = closed[closed["date"] == today]["pnl"].sum()
        cap = account * daily_loss_cap / 100
        if today_pnl <= -cap:
            st.error(f"Daily loss cap hit ({today_pnl:,.2f}). Stop trading for today.")
        else:
            st.success(f"Today's P&L: {today_pnl:,.2f} of a {cap:,.2f} cap.")
