import pandas as pd
import plotly.express as px
import streamlit as st

from wildcat_data import (
    load_tables, build_monthly,
    ending_aum, total_fees, net_flows, effective_fee_rate_bps, money,
)

st.set_page_config(page_title="Wildcat Capital — KPI Overview", layout="wide")

BLUE = "#118DFF"
GREY = "#C8C8C8"


@st.cache_data
def get_monthly():
    """Read the CSVs and build the monthly table once; Streamlit reuses the result."""
    return build_monthly(load_tables())


def pct_change(current, previous, previous_year):
    """Percent change from previous to current, as text like '+19.6% vs 2023'."""
    if previous == 0:
        return None
    return f"{(current - previous) / abs(previous):+.1%} vs {previous_year}"


st.title("Wildcat Capital — KPI Overview")

monthly = get_monthly()

# --- Sidebar filters ----------------------------------------------------------
st.sidebar.header("Filters")

years = sorted(int(y) for y in monthly["year"].unique())
year = st.sidebar.selectbox("Year", years, index=len(years) - 1)

all_tiers = sorted(monthly["client_tier"].unique())
tiers = st.sidebar.multiselect("Client tier", all_tiers, default=all_tiers)

all_regions = sorted(monthly["region"].unique())
regions = st.sidebar.multiselect("Region", all_regions, default=all_regions)

# Rows matching the tier and region filters (all years; used by the Trend tab).
filtered = monthly[monthly["client_tier"].isin(tiers) & monthly["region"].isin(regions)]

if filtered.empty:
    st.warning("No data for these filters. Pick at least one client tier and one region.")
    st.stop()

# Rows for the selected year, and for the year before (for the % change).
current = filtered[filtered["year"] == year]
previous = filtered[filtered["year"] == year - 1]

# The filters can match other years but not this one. Say so instead of crashing.
if current.empty:
    st.info(f"No data for {year} with these filters. The Trend tab still shows the other years.")

# --- KPI cards ------------------------------------------------------------------
col1, col2, col3, col4 = st.columns(4)

with col1:
    st.metric(
        f"Ending AUM ({year})",
        money(ending_aum(current)),
        # No arrow when this year has no rows: a fake "-100%" would look like a collapse.
        delta=None if current.empty else pct_change(ending_aum(current), ending_aum(previous), year - 1),
        border=True,
    )

with col2:
    st.metric(
        f"Total Fees ({year})",
        money(total_fees(current)),
        delta=None if current.empty else pct_change(total_fees(current), total_fees(previous), year - 1),
        border=True,
    )

with col3:
    st.metric(
        f"Net Flows ({year})",
        money(net_flows(current)),
        delta=None if current.empty else pct_change(net_flows(current), net_flows(previous), year - 1),
        border=True,
    )

fee_rate = effective_fee_rate_bps(current)  # NaN when there is no fee basis

with col4:
    st.metric(
        f"Effective Fee Rate ({year})",
        "—" if pd.isna(fee_rate) else f"{fee_rate:.1f} bps",
        border=True,
    )

# --- Chart tabs -----------------------------------------------------------------
tab_trend, tab_tiers, tab_advisors = st.tabs(["Trend", "Fees by tier", "Top advisors"])

with tab_trend:
    # AUM is a balance: add it up across tiers and advisors WITHIN each month only.
    aum_by_month = filtered.groupby("month", as_index=False)["ending_aum"].sum()
    # A month with fees or flows but no snapshots sums to 0 AUM. Treat it as missing
    # (NaN) so the line shows a gap there instead of dropping to $0.
    aum_by_month["ending_aum"] = aum_by_month["ending_aum"].replace(0, float("nan"))
    aum_by_month["aum_billions"] = aum_by_month["ending_aum"] / 1e9

    fig = px.line(
        aum_by_month,
        x="month",
        y="aum_billions",
        markers=True,
        title="Ending AUM by Month",
    )
    fig.update_yaxes(rangemode="tozero", tickprefix="$", ticksuffix="B", title="Ending AUM")
    fig.update_xaxes(title="Month")
    fig.update_traces(hovertemplate="%{x|%b %Y}<br>Ending AUM: $%{y:.2f}B<extra></extra>")

    st.plotly_chart(fig, width="stretch")

with tab_tiers:
    if current.empty:
        st.info(f"No data for {year} with these filters.")
    else:
        # Total fees per client tier, using total_fees() from wildcat_data.py.
        tier_rows = []
        for tier, tier_df in current.groupby("client_tier"):
            tier_rows.append({"client_tier": tier, "fees": total_fees(tier_df)})
        tier_fees = pd.DataFrame(tier_rows).sort_values("fees")  # smallest first = bottom bar

        top_tier = tier_fees["client_tier"].iloc[-1]
        colors = [BLUE if t == top_tier else GREY for t in tier_fees["client_tier"]]

        fig = px.bar(
            tier_fees,
            x="fees",
            y="client_tier",
            orientation="h",
            title=f"{top_tier} generates the most fees in {year}",
        )
        fig.update_traces(marker_color=colors, hovertemplate="%{y}: $%{x:,.0f}<extra></extra>")
        fig.update_xaxes(tickprefix="$", tickformat="~s", title="Total fees")
        fig.update_yaxes(title="Client tier")
        fig.update_layout(showlegend=False)

        st.plotly_chart(fig, width="stretch")

with tab_advisors:
    if current.empty:
        st.info(f"No data for {year} with these filters.")
    else:
        # Fees and fee rate per advisor, using total_fees() and effective_fee_rate_bps().
        advisor_rows = []
        for (advisor, region), advisor_df in current.groupby(["advisor", "region"]):
            advisor_rows.append({
                "Advisor": advisor,
                "Region": region,
                "Fees": total_fees(advisor_df),
                "Fee rate (bps)": effective_fee_rate_bps(advisor_df),
            })
        top10 = pd.DataFrame(advisor_rows).nlargest(10, "Fees")

        fig = px.bar(
            top10.sort_values("Fees"),  # smallest first = bottom bar, so the largest is on top
            x="Fees",
            y="Advisor",
            orientation="h",
            title=f"Top {len(top10)} advisors by fees in {year}",  # fewer than 10 if filters are narrow
        )
        fig.update_traces(marker_color=BLUE, hovertemplate="%{y}: $%{x:,.0f}<extra></extra>")
        fig.update_xaxes(tickprefix="$", tickformat="~s", title="Total fees")
        fig.update_yaxes(title=None)

        st.plotly_chart(fig, width="stretch")

        st.dataframe(
            top10,
            hide_index=True,
            width="stretch",
            column_config={
                "Fees": st.column_config.NumberColumn("Fees", format="dollar"),
                "Fee rate (bps)": st.column_config.NumberColumn("Fee rate (bps)", format="%.1f"),
            },
        )

        st.download_button(
            "Download table as CSV",
            data=top10.to_csv(index=False).encode("utf-8"),
            file_name=f"top_advisors_{year}.csv",
            mime="text/csv",
        )
