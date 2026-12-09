"""Final Trades scorecard - Streamlit dashboard (MIS3060 ICE 14).

Run from the ice14 folder:  .venv\\Scripts\\streamlit run app.py
All numbers come from the functions in market.py; this file only displays them.
"""
from datetime import date, timedelta

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import market as m

BLUE, ORANGE, GREY = "#1f77b4", "#ff7f0e", "#7f7f7f"

st.set_page_config(page_title="Final Trades Scorecard", layout="wide")


def money(x: float) -> str:
    """Format dollars with the minus sign in front: -$1,041 (not $-1,041)."""
    sign = "-" if x < 0 else ""
    return f"{sign}${abs(x):,.0f}"


def show_table(df: pd.DataFrame, pct_cols=(), money_cols=(), **kwargs):
    """Show a table with returns as percentages and P&L as whole dollars (display only)."""
    view = df.copy()
    config = {}
    for c in pct_cols:
        view[c] = view[c] * 100
        config[c] = st.column_config.NumberColumn(c, format="%.1f%%")
    for c in money_cols:
        config[c] = st.column_config.NumberColumn(f"{c} ($)", format="%.0f")
    for c in view.columns:
        if pd.api.types.is_datetime64_any_dtype(view[c]):
            config[c] = st.column_config.DateColumn(c, format="YYYY-MM-DD")
    st.dataframe(view, column_config=config, hide_index=True, width="stretch", **kwargs)


# ---------------------------------------------------------------- data (cached for 6 hours)
@st.cache_data(ttl=6 * 60 * 60, show_spinner="Loading prices...")
def load_data(live: bool):
    trades = m.load_trades()
    tickers = sorted(set(trades["ticker"]) | {m.BENCH})
    end = (date.today() + timedelta(days=1)).isoformat()    # Yahoo's end date is exclusive
    prices, source = m.get_prices(tickers, m.PRICE_START, end, live=live)
    return trades, prices, source


# ---------------------------------------------------------------- sidebar
st.sidebar.header("Settings")
live = st.sidebar.toggle("Try live prices (Yahoo Finance)", value=False,
                         help="Downloads about 300 tickers - can take a minute. Falls back to the snapshot if it fails.")

horizon_labels = list(m.HORIZONS.keys())
horizon_label = st.sidebar.selectbox("Holding period", horizon_labels,
                                     index=horizon_labels.index("12 months (252 trading days)"))
horizon_days = m.HORIZONS[horizon_label]

trades, prices, source = load_data(live)

all_analysts = sorted(trades["guest"].unique())
analysts = st.sidebar.multiselect("Analysts to include", all_analysts, default=all_analysts)

# ---------------------------------------------------------------- title and data notes
st.title("Would following CNBC's 2025 \"Final Trades\" have beaten the market?")

picked = trades[trades["guest"].isin(analysts)]
if picked.empty:
    st.warning("No analysts selected. Pick at least one in the sidebar.")
    st.stop()

r = m.mention_returns(picked, prices, horizon_days)
s = m.summary(r)

last_price_date = prices["date"].max().date()
no_price = (~picked["ticker"].isin(set(prices["ticker"]))).sum()
other_skipped = len(picked) - s["mentions"] - no_price
reasons = []
if no_price:
    reasons.append(f"{no_price} have no prices in the data")
if other_skipped:
    reasons.append(f"{other_skipped} have not reached the holding period yet or miss a price on the buy/sell day")
skipped_text = f" Skipped: {'; '.join(reasons)}." if reasons else ""

st.caption(f"Prices: **{source}** · last price date **{last_price_date}** · "
           f"**{s['mentions']} of {len(picked)}** mentions included.{skipped_text}")
if live and source != "live (Yahoo Finance)":
    st.caption("Live download failed or was incomplete, so the snapshot is shown instead.")

if r.empty:
    st.warning("No mentions have a result for this holding period and these analysts. "
               "Try a shorter holding period or more analysts.")
    st.stop()

# ---------------------------------------------------------------- KPI cards
st.subheader(f"Holding period: {horizon_label}, $1,000 per mention")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Mentions included", f"{s['mentions']:,}")
c2.metric("Average return", f"{s['avg_return']:.1%}",
          delta=f"{s['avg_excess']:+.1%} vs SPY")
c3.metric("Share that beat SPY", f"{s['hit_rate']:.0%}")
c4.metric("Total P&L ($1,000 each)", money(s["pnl"]))

# ---------------------------------------------------------------- four tabs
tab1, tab2, tab3, tab4 = st.tabs(["Holding period", "Follow the picks", "Analysts", "Mentions"])

# ---- Tab 1: does holding longer help? (same mentions at every point)
with tab1:
    hc = m.holding_curve(picked, prices)
    if hc.empty or hc["mentions"].iloc[0] == 0:
        st.warning("None of the selected mentions have reached 12 months yet, so there is no curve to show.")
    else:
        n_beat = int((hc["avg_excess"] > 0).sum())
        last = hc.iloc[-1]
        title = (f"Picks beat SPY at {n_beat} of {len(hc)} holding periods; "
                 f"after {int(last['months'])} months the gap is {last['avg_excess']:+.1%}")
        fig = go.Figure()
        fig.add_scatter(x=hc["months"], y=hc["avg_return"], mode="lines+markers", name="Picks", line_color=BLUE)
        fig.add_scatter(x=hc["months"], y=hc["avg_spy_return"], mode="lines+markers", name="SPY", line_color=GREY)
        fig.update_layout(title=title, xaxis_title="Months held", yaxis_title="Average return",
                          yaxis_tickformat=".0%", xaxis_tickvals=list(hc["months"]))
        st.plotly_chart(fig, width="stretch")
        show_table(hc, pct_cols=["avg_return", "avg_spy_return", "avg_excess", "hit_rate"], money_cols=["pnl"])
        st.caption(f"Uses the same {int(hc['mentions'].iloc[0])} mentions at every point: "
                   "only those held for a full 12 months by the last price date.")

# ---- Tab 2: buy every pick and never sell, vs the same dollars in SPY
with tab2:
    pc = m.portfolio_curve(picked, prices)
    if pc.empty:
        st.warning("No mentions could be bought, so there is no portfolio to show.")
    else:
        end = pc.iloc[-1]
        picks_gain = end["picks_value"] / end["invested"] - 1
        spy_gain = end["spy_value"] / end["invested"] - 1
        k1, k2, k3 = st.columns(3)
        k1.metric("Dollars invested", money(end["invested"]))
        k2.metric("Picks portfolio", money(end["picks_value"]), delta=f"{picks_gain:+.1%}")
        k3.metric("Same dollars in SPY", money(end["spy_value"]), delta=f"{spy_gain:+.1%}")

        gap = end["picks_value"] - end["spy_value"]
        title = (f"Following the picks ended {money(abs(gap))} "
                 f"{'above' if gap >= 0 else 'below'} SPY on {end['date'].date()}")
        fig = go.Figure()
        fig.add_scatter(x=pc["date"], y=pc["picks_value"], name="Picks portfolio", line_color=BLUE)
        fig.add_scatter(x=pc["date"], y=pc["spy_value"], name="Same dollars in SPY", line_color=GREY)
        fig.add_scatter(x=pc["date"], y=pc["invested"], name="Dollars invested",
                        line=dict(color="black", dash="dot"))
        fig.update_layout(title=title, yaxis_title="Value ($)", yaxis_tickprefix="$", yaxis_tickformat=",.0f")
        st.plotly_chart(fig, width="stretch")

# ---- Tab 3: which analysts beat SPY? (selected holding period)
with tab3:
    by_analyst = pd.DataFrame([{"analyst": g, **m.summary(grp)} for g, grp in r.groupby("guest")])
    min_n = st.slider("Minimum number of mentions", 1, int(by_analyst["mentions"].max()),
                      min(5, int(by_analyst["mentions"].max())))
    shown = by_analyst[by_analyst["mentions"] >= min_n].sort_values("avg_excess")
    if shown.empty:
        st.warning("No analyst has that many mentions. Lower the slider.")
    else:
        n_pos = int((shown["avg_excess"] > 0).sum())
        title = f"{n_pos} of {len(shown)} analysts beat SPY on average ({horizon_label}, at least {min_n} mentions)"
        fig = px.bar(shown, x="avg_excess", y="analyst", orientation="h",
                     color=shown["avg_excess"].gt(0).map({True: "Beat SPY", False: "Trailed SPY"}),
                     color_discrete_map={"Beat SPY": BLUE, "Trailed SPY": ORANGE},
                     labels={"avg_excess": "Average excess return vs SPY", "analyst": "", "color": ""})
        fig.update_layout(title=title, xaxis_tickformat=".0%", height=max(350, 28 * len(shown)))
        fig.update_yaxes(categoryorder="array", categoryarray=list(shown["analyst"]))
        st.plotly_chart(fig, width="stretch")
        show_table(shown.sort_values("avg_excess", ascending=False),
                   pct_cols=["avg_return", "avg_spy_return", "avg_excess", "hit_rate"], money_cols=["pnl"])

# ---- Tab 4: every mention
with tab4:
    title = (f"{s['hit_rate']:.0%} of mentions beat SPY; "
             f"the median mention returned {r['excess'].median():+.1%} vs SPY")
    fig = px.histogram(r, x="excess", nbins=50, color_discrete_sequence=[BLUE],
                       labels={"excess": "Excess return vs SPY"})
    fig.add_vline(x=0, line_dash="dash", line_color="black")
    fig.update_layout(title=title, xaxis_tickformat=".0%", yaxis_title="Number of mentions")
    st.plotly_chart(fig, width="stretch")

    cols = ["episode_date", "guest", "ticker", "company", "return", "spy_return", "excess", "pnl"]
    pcts = ["return", "spy_return", "excess"]
    left, right = st.columns(2)
    with left:
        st.markdown("**Best 10 mentions** (by excess vs SPY)")
        show_table(r.nlargest(10, "excess")[cols], pct_cols=pcts, money_cols=["pnl"])
    with right:
        st.markdown("**Worst 10 mentions** (by excess vs SPY)")
        show_table(r.nsmallest(10, "excess")[cols], pct_cols=pcts, money_cols=["pnl"])

    with st.expander(f"All mentions ({len(r)})"):
        show_table(r, pct_cols=pcts, money_cols=["pnl"])
        st.download_button("Download as CSV", r.to_csv(index=False).encode("utf-8"),
                           file_name="final_trades_returns.csv", mime="text/csv")

st.info("Educational analysis, not investment advice.")
