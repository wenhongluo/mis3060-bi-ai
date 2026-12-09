"""Final Trades dashboard (MIS3060 Week 14).

Would following the 2025 CNBC Halftime Report "Final Trades" picks have beaten the market?
All numbers come from market.py; this file only displays them.
Run with:  streamlit run app.py
"""
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import market

st.set_page_config(page_title="Final Trades Scorecard", page_icon="📈", layout="wide")


# ---------- small helpers for showing numbers ----------
def pct(x, signed=False):
    """0.1234 -> '12.3%' (or '+12.3%' when signed=True)."""
    if x is None or pd.isna(x):
        return "n/a"
    return f"{x:+.1%}" if signed else f"{x:.1%}"


def money(x):
    """1041 -> '$1,041' and -1041 -> '-$1,041' (minus sign before the dollar sign)."""
    if x is None or pd.isna(x):
        return "n/a"
    return f"-${abs(x):,.0f}" if x < 0 else f"${x:,.0f}"


# ---------- data (cached for 6 hours) ----------
@st.cache_data(ttl=6 * 60 * 60, show_spinner="Loading picks and prices...")
def load_data(live: bool):
    trades = market.load_trades()
    tickers = list(trades["ticker"].unique()) + [market.BENCH]
    end = (pd.Timestamp.today().normalize() + pd.Timedelta(days=1)).strftime("%Y-%m-%d")  # include today
    prices, source = market.get_prices(tickers, market.PRICE_START, end, live=live)
    return trades, prices, source


@st.cache_data(ttl=6 * 60 * 60, show_spinner="Building holding-period curve...")
def cached_holding_curve(live: bool, guests: tuple):
    trades, prices, _ = load_data(live)
    return market.holding_curve(trades[trades["guest"].isin(guests)], prices)


@st.cache_data(ttl=6 * 60 * 60, show_spinner="Building portfolio...")
def cached_portfolio_curve(live: bool, guests: tuple):
    trades, prices, _ = load_data(live)
    return market.portfolio_curve(trades[trades["guest"].isin(guests)], prices)


BLUE, ORANGE, GREY = "#1f77b4", "#ff7f0e", "#7f7f7f"
PCT = st.column_config.NumberColumn(format="percent")    # shows 0.123 as 12.30%
USD = st.column_config.NumberColumn(format="dollar")     # shows 1041 as $1,041.00
DATE = st.column_config.DateColumn(format="YYYY-MM-DD")


# ---------- sidebar ----------
st.sidebar.header("Settings")
live = st.sidebar.toggle("Try live prices (Yahoo Finance)", value=False,
                         help="Downloads ~300 tickers, so it is slow. Falls back to the snapshot if it fails.")
horizon_label = st.sidebar.selectbox("Holding period", list(market.HORIZONS),
                                     index=list(market.HORIZONS).index("12 months (252 trading days)"))
horizon_days = market.HORIZONS[horizon_label]

trades, prices, source = load_data(live)
all_guests = sorted(trades["guest"].unique())
guests = st.sidebar.multiselect("Analysts to include", all_guests, default=all_guests)

# ---------- title and captions ----------
st.title("📈 Final Trades Scorecard: 2025 CNBC Halftime Report picks")
st.caption("Would putting $1,000 into every 2025 \"Final Trade\" have beaten simply buying the S&P 500 (SPY)?")

picked = trades[trades["guest"].isin(guests)]
if picked.empty:
    st.warning("No analysts selected. Pick at least one analyst in the sidebar.")
    st.stop()

r = market.mention_returns(picked, prices, horizon_days)
s = market.summary(r)

last_date = prices["date"].max().date()
skipped = len(picked) - s["mentions"]
st.caption(
    f"Prices: **{source}** · last price date **{last_date}** · "
    f"**{s['mentions']} of {len(picked)} mentions included** for *{horizon_label}*."
    + (f" {skipped} skipped because they have not been held that long yet or their prices are missing."
       if skipped else "")
)

if s["mentions"] == 0:
    st.warning("No mentions have reached this holding period with the current filters. "
               "Try a shorter holding period or more analysts.")
    st.stop()

# ---------- KPI cards ----------
c1, c2, c3, c4 = st.columns(4)
c1.metric("Mentions included", f"{s['mentions']:,}", border=True)
c2.metric("Average return", pct(s["avg_return"]),
          delta=f"{pct(s['avg_excess'], signed=True)} vs SPY", border=True)
c3.metric("Share that beat SPY", pct(s["hit_rate"]), border=True)
c4.metric("Total P&L ($1,000 each)", money(s["pnl"]), border=True)

# ---------- tabs ----------
tab1, tab2, tab3, tab4 = st.tabs(["Holding period", "Follow the picks", "Analysts", "Mentions"])

# 1) Holding period: same mentions at 3, 6, 9 and 12 months
with tab1:
    hc = cached_holding_curve(live, tuple(guests))
    if hc.empty or hc["mentions"].iloc[0] == 0:
        st.info("No mentions have been held for the full 12 months with these filters yet.")
    else:
        ex = hc["avg_excess"]
        if (ex < 0).all():
            title = f"Picks trail SPY at every holding period; the gap reaches {pct(ex.iloc[-1], True)} at 12 months"
        elif (ex > 0).all():
            title = f"Picks beat SPY at every holding period; the lead is {pct(ex.iloc[-1], True)} at 12 months"
        else:
            title = f"Mixed: picks vs SPY ranges from {pct(ex.min(), True)} to {pct(ex.max(), True)}"
        fig = go.Figure()
        fig.add_scatter(x=hc["months"], y=hc["avg_return"], name="Picks", mode="lines+markers",
                        line=dict(color=BLUE, width=3))
        fig.add_scatter(x=hc["months"], y=hc["avg_spy_return"], name="SPY", mode="lines+markers",
                        line=dict(color=GREY, width=3, dash="dash"))
        fig.update_layout(title=title, xaxis_title="Months held", yaxis_title="Average return",
                          yaxis_tickformat=".0%", xaxis=dict(tickvals=list(hc["months"])), hovermode="x unified")
        st.plotly_chart(fig, width="stretch")
        st.dataframe(hc, hide_index=True, width="stretch",
                     column_config={"avg_return": PCT, "avg_spy_return": PCT, "avg_excess": PCT,
                                    "hit_rate": PCT, "pnl": USD})
        st.caption(f"Uses the same {hc['mentions'].iloc[0]} mentions at every point: only those held at "
                   f"least 12 months, so the 3-month and 12-month numbers are comparable.")

# 2) Follow the picks: buy every mention, never sell, vs SPY
with tab2:
    pc = cached_portfolio_curve(live, tuple(guests))
    if pc.empty:
        st.info("No mentions could be bought with these filters.")
    else:
        last = pc.iloc[-1]
        picks_gain = last["picks_value"] / last["invested"] - 1
        spy_gain = last["spy_value"] / last["invested"] - 1
        k1, k2, k3 = st.columns(3)
        k1.metric("Dollars invested", money(last["invested"]), border=True)
        k2.metric("Picks portfolio", money(last["picks_value"]), delta=pct(picks_gain, True), border=True)
        k3.metric("Same dollars in SPY", money(last["spy_value"]), delta=pct(spy_gain, True), border=True)

        winner = "the picks" if picks_gain > spy_gain else "SPY"
        title = (f"Following the picks returned {pct(picks_gain, True)} vs {pct(spy_gain, True)} for SPY "
                 f"as of {last['date'].date()}: {winner} came out ahead")
        fig = go.Figure()
        fig.add_scatter(x=pc["date"], y=pc["picks_value"], name="Picks portfolio", line=dict(color=BLUE))
        fig.add_scatter(x=pc["date"], y=pc["spy_value"], name="Same dollars in SPY", line=dict(color=GREY))
        fig.add_scatter(x=pc["date"], y=pc["invested"], name="Dollars invested",
                        line=dict(color="black", dash="dot", shape="hv"))
        fig.update_layout(title=title, yaxis_title="Value ($)", yaxis_tickprefix="$", yaxis_tickformat=",.0f",
                          hovermode="x unified")
        st.plotly_chart(fig, width="stretch")
        st.caption("$1,000 goes in on each pick's entry day and is never sold, so this tab does not "
                   "depend on the holding period chosen in the sidebar.")

# 3) Analysts: average excess vs SPY for each analyst
with tab3:
    by_guest = pd.DataFrame([{"guest": g, **market.summary(grp)} for g, grp in r.groupby("guest")])
    max_n = int(by_guest["mentions"].max())
    min_n = st.slider("Minimum mentions per analyst", 1, max(max_n, 2), min(5, max_n))
    shown = by_guest[by_guest["mentions"] >= min_n].sort_values("avg_excess")
    if shown.empty:
        st.info("No analyst has that many mentions. Lower the slider.")
    else:
        n_beat = int((shown["avg_excess"] > 0).sum())
        best = shown.iloc[-1]
        title = (f"{n_beat} of {len(shown)} analysts beat SPY on average; "
                 f"best: {best['guest']} ({pct(best['avg_excess'], True)})")
        colors = [BLUE if v > 0 else ORANGE for v in shown["avg_excess"]]
        fig = go.Figure(go.Bar(x=shown["avg_excess"], y=shown["guest"], orientation="h", marker_color=colors,
                               customdata=shown["mentions"],
                               hovertemplate="%{y}: %{x:+.1%} vs SPY (%{customdata} mentions)<extra></extra>"))
        fig.update_layout(title=title, xaxis_title=f"Average excess return vs SPY ({horizon_label})",
                          xaxis_tickformat="+.0%", height=max(350, 28 * len(shown) + 120))
        st.plotly_chart(fig, width="stretch")
        st.dataframe(shown.sort_values("avg_excess", ascending=False), hide_index=True, width="stretch",
                     column_config={"avg_return": PCT, "avg_spy_return": PCT, "avg_excess": PCT,
                                    "hit_rate": PCT, "pnl": USD})

# 4) Mentions: distribution, best and worst
with tab4:
    share_behind = (r["excess"] < 0).mean()
    title = (f"{pct(share_behind)} of mentions trailed SPY; "
             f"the typical (median) pick was {pct(r['excess'].median(), True)} vs SPY")
    fig = px.histogram(r, x="excess", nbins=50, color_discrete_sequence=[BLUE])
    fig.add_vline(x=0, line_dash="dash", line_color="black", annotation_text="SPY")
    fig.update_layout(title=title, xaxis_title=f"Excess return vs SPY ({horizon_label})",
                      yaxis_title="Number of mentions", xaxis_tickformat="+.0%", bargap=0.05)
    st.plotly_chart(fig, width="stretch")

    cols = ["episode_date", "guest", "ticker", "company", "return", "spy_return", "excess", "pnl"]
    cfg = {"episode_date": DATE, "return": PCT, "spy_return": PCT, "excess": PCT, "pnl": USD}
    left, right = st.columns(2)
    with left:
        st.subheader("Best 10 vs SPY")
        st.dataframe(r.nlargest(10, "excess")[cols], hide_index=True, column_config=cfg)
    with right:
        st.subheader("Worst 10 vs SPY")
        st.dataframe(r.nsmallest(10, "excess")[cols], hide_index=True, column_config=cfg)

    with st.expander(f"All mentions ({len(r)})"):
        st.dataframe(r, hide_index=True, width="stretch",
                     column_config={**cfg, "entry_date": DATE, "exit_date": DATE})
        st.download_button("Download as CSV", r.to_csv(index=False).encode("utf-8"),
                           file_name=f"final_trades_{horizon_days or 'latest'}.csv", mime="text/csv")

st.info("Educational analysis, not investment advice.")
