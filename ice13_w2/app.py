import base64
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from wildcat_data import (
    load_tables, build_monthly,
    ending_aum, total_fees, net_flows, effective_fee_rate_bps, money,
)

st.set_page_config(page_title="Wildcat Capital — KPI Overview", layout="wide")

# ---------------------------------------------------------------------------
# Background photo: St. Thomas of Villanova Church, by Carol M. Highsmith,
# Library of Congress (public domain). Skipped if the file isn't there.
# ---------------------------------------------------------------------------
BACKGROUND = Path(__file__).resolve().parent / "villanova_background.jpg"


@st.cache_data
def image_as_text(path):
    """Read an image file once and turn it into text the web page can embed."""
    return base64.b64encode(Path(path).read_bytes()).decode()


if BACKGROUND.exists():
    picture = image_as_text(str(BACKGROUND))
    st.markdown(
        f"""
        <style>
        [data-testid="stApp"] {{
            background-image:
                linear-gradient(rgba(255, 255, 255, 0.88), rgba(255, 255, 255, 0.88)),
                url("data:image/jpeg;base64,{picture}");
            background-size: cover;
            background-position: center;
            background-attachment: fixed;
        }}
        [data-testid="stHeader"] {{ background: transparent; }}
        </style>
        """,
        unsafe_allow_html=True,
    )


@st.cache_data
def get_monthly():
    """Read the CSVs and build the monthly table once; reuse it on every rerun."""
    return build_monthly(load_tables())


def pct_change(new, old, label):
    """Percent change from old to new, as text like '+14.2% vs 2023'."""
    if old == 0:
        return None
    change = (new - old) / abs(old) * 100
    return f"{change:+.1f}% vs {label}"


def describe(selected, all_options):
    """Text for the caption: 'All', 'None', or the picked names."""
    if len(selected) == 0:
        return "None"
    if len(selected) == len(all_options):
        return "All"
    return ", ".join(selected)


monthly = get_monthly()

# ---------------------------------------------------------------------------
# Sidebar filters
# ---------------------------------------------------------------------------
all_years = sorted(int(y) for y in monthly["year"].unique())
all_tiers = sorted(monthly["client_tier"].unique())
all_regions = sorted(monthly["region"].unique())

st.sidebar.header("Filters")
year = st.sidebar.select_slider("Year", options=all_years, value=all_years[-1])
tiers = st.sidebar.multiselect("Client tier", all_tiers, default=all_tiers)
regions = st.sidebar.multiselect("Region", all_regions, default=all_regions)

if BACKGROUND.exists():
    st.sidebar.caption(
        "Background photo: Carol M. Highsmith, Library of Congress (public domain)"
    )

# ---------------------------------------------------------------------------
# THE ONE PLACE WHERE FILTERS ARE APPLIED. Everything below uses `filtered`.
# ---------------------------------------------------------------------------
filtered = monthly[monthly["client_tier"].isin(tiers) & monthly["region"].isin(regions)]

this_year = filtered[filtered["year"] == year]
prior_year = filtered[filtered["year"] == year - 1]

# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------
st.title("Wildcat Capital — KPI Overview")
st.caption(
    f"Year: {year}  ·  Client tiers: {describe(tiers, all_tiers)}  ·  "
    f"Regions: {describe(regions, all_regions)}"
)

if this_year.empty:
    st.warning(
        "No data matches these filters. Pick at least one client tier and "
        "one region in the sidebar."
    )
    st.stop()

aum_now, fees_now = ending_aum(this_year), total_fees(this_year)
flows_now, rate_now = net_flows(this_year), effective_fee_rate_bps(this_year)

if prior_year.empty:
    aum_delta = fees_delta = flows_delta = None
else:
    aum_delta = pct_change(aum_now, ending_aum(prior_year), year - 1)
    fees_delta = pct_change(fees_now, total_fees(prior_year), year - 1)
    flows_delta = pct_change(flows_now, net_flows(prior_year), year - 1)

col1, col2, col3, col4 = st.columns(4)
col1.metric("Ending AUM", money(aum_now), aum_delta, border=True)
col2.metric("Total Fees", money(fees_now), fees_delta, border=True)
col3.metric("Net Flows", money(flows_now), flows_delta, border=True)
col4.metric("Effective Fee Rate", f"{rate_now:.1f} bps", border=True)

BLUE, GREY = "#118DFF", "#C8C8C8"
TREND_BLUE = "#0068C9"  # same as primaryColor in .streamlit/config.toml

tab_trend, tab_tier, tab_advisors = st.tabs(["Trend", "Fees by tier", "Top advisors"])

# ---------------------------------------------------------------------------
# Tab 1: Trend (all years, selected tiers and regions)
# ---------------------------------------------------------------------------
with tab_trend:
    # Ending AUM by month: add up AUM across tiers and advisors within each month only.
    aum_by_month = filtered.groupby("month", as_index=False)["ending_aum"].sum()
    aum_by_month["aum_billions"] = aum_by_month["ending_aum"] / 1e9

    fig = px.line(
        aum_by_month,
        x="month",
        y="aum_billions",
        markers=True,
        title="Ending AUM by Month",
        labels={"month": "Month", "aum_billions": "Ending AUM"},
    )
    fig.update_yaxes(rangemode="tozero", tickprefix="$", ticksuffix="B")
    fig.update_traces(
        line_color=TREND_BLUE,
        hovertemplate="%{x|%b %Y}<br>$%{y:.2f}B<extra></extra>",
    )

    st.plotly_chart(fig, width="stretch")

# ---------------------------------------------------------------------------
# Tab 2: Fees by tier (selected year)
# ---------------------------------------------------------------------------
with tab_tier:
    fees_by_tier = this_year.groupby("client_tier", as_index=False)["fees"].sum()
    fees_by_tier = fees_by_tier.sort_values("fees")  # smallest first = bottom of chart
    top_tier = fees_by_tier["client_tier"].iloc[-1]   # last row = largest
    fees_by_tier["highlight"] = (fees_by_tier["client_tier"] == top_tier).map(
        {True: "top", False: "other"}
    )

    fig = px.bar(
        fees_by_tier,
        x="fees",
        y="client_tier",
        orientation="h",
        color="highlight",
        color_discrete_map={"top": BLUE, "other": GREY},
        title=f"{top_tier} generates the most fees in {year}",
        labels={"fees": "Total fees", "client_tier": "Client tier"},
    )
    fig.update_layout(showlegend=False)
    fig.update_yaxes(categoryorder="array", categoryarray=fees_by_tier["client_tier"])
    fig.update_xaxes(tickprefix="$", tickformat="~s")
    fig.update_traces(hovertemplate="%{y}: $%{x:,.0f}<extra></extra>")

    st.plotly_chart(fig, width="stretch")

# ---------------------------------------------------------------------------
# Tab 3: Top 10 advisors by fees (selected year)
# ---------------------------------------------------------------------------
with tab_advisors:
    by_advisor = this_year.groupby(["advisor", "region"])
    advisor_table = pd.DataFrame({
        "fees": by_advisor.apply(total_fees),
        "fee_rate_bps": by_advisor.apply(effective_fee_rate_bps),
    }).reset_index()
    top10 = advisor_table.nlargest(10, "fees")

    fig = px.bar(
        top10.sort_values("fees"),  # smallest first = bottom of chart
        x="fees",
        y="advisor",
        orientation="h",
        title=f"Top {len(top10)} advisors by fees in {year}",
        labels={"fees": "Total fees", "advisor": "Advisor"},
    )
    fig.update_traces(marker_color=BLUE, hovertemplate="%{y}: $%{x:,.0f}<extra></extra>")
    fig.update_xaxes(tickprefix="$", tickformat="~s")

    st.plotly_chart(fig, width="stretch")

    st.dataframe(
        top10,
        hide_index=True,
        column_config={
            "advisor": st.column_config.TextColumn("Advisor"),
            "region": st.column_config.TextColumn("Region"),
            "fees": st.column_config.NumberColumn("Fees", format="dollar"),
            "fee_rate_bps": st.column_config.NumberColumn("Fee rate (bps)", format="%.1f"),
        },
    )

    st.download_button(
        "Download table as CSV",
        data=top10.round({"fees": 2, "fee_rate_bps": 1}).to_csv(index=False),
        file_name=f"top_advisors_{year}.csv",
        mime="text/csv",
    )
