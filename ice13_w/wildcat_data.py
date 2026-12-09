"""Data layer for the Wildcat Streamlit dashboard.

This file loads the Wildcat CSV files and builds one monthly table
(month x client_tier x advisor_id) that the dashboard's KPI functions
will use.
"""

from pathlib import Path

import pandas as pd

# The data/wildcat folder sitting next to this file.
# Built from this file's own location, so it works on any computer.
DATA_DIR = Path(__file__).resolve().parent / "data" / "wildcat"

# The five files we need, and which columns in each are dates.
TABLE_DATE_COLUMNS = {
    "dim_client": [],
    "dim_advisor": [],
    "fact_portfolio_snapshot": ["snapshot_date"],
    "fact_fees": ["fee_date"],
    "fact_transactions": ["txn_date"],
}

KEYS = ["month", "client_tier", "advisor_id"]


def load_tables():
    """Read the five CSV files and return them in a dictionary.

    Keys are the file names without ".csv", for example
    tables["fact_fees"].
    """
    tables = {}
    for name, date_cols in TABLE_DATE_COLUMNS.items():
        tables[name] = pd.read_csv(DATA_DIR / f"{name}.csv", parse_dates=date_cols)

    # Full advisor name, e.g. "Danielle Johnson".
    advisors = tables["dim_advisor"]
    advisors["advisor"] = advisors["first_name"] + " " + advisors["last_name"]

    return tables


def build_monthly(tables):
    """Return one row per month x client_tier x advisor_id.

    Columns: month, year, client_tier, advisor_id, advisor, region,
    ending_aum, clients, fees, fee_basis, net_flows.

    Business rule: AUM is a balance. It is summed across clients within
    one month here; it must never be summed across months.
    """
    client_tier = tables["dim_client"][["client_id", "client_tier"]]

    # a. Snapshots -> ending AUM and number of clients per group.
    snap = tables["fact_portfolio_snapshot"].merge(client_tier, on="client_id", how="left")
    snap["month"] = snap["snapshot_date"]
    # dropna=False: keep rows with a blank tier or advisor instead of dropping them.
    snap_monthly = snap.groupby(KEYS, as_index=False, dropna=False).agg(
        ending_aum=("aum", "sum"),
        clients=("client_id", "nunique"),
    )

    # b. Fees -> total fees and the AUM they were charged on.
    fees = tables["fact_fees"].merge(client_tier, on="client_id", how="left")
    fees["month"] = fees["fee_date"]
    fee_monthly = fees.groupby(KEYS, as_index=False, dropna=False).agg(
        fees=("amount", "sum"),
        fee_basis=("aum_basis", "sum"),
    )

    # c. Transactions -> net flows (deposits minus withdrawals).
    txn = tables["fact_transactions"]
    txn = txn[txn["txn_type"].isin(["Deposit", "Withdrawal"])].copy()
    txn = txn.merge(client_tier, on="client_id", how="left")
    # First day of the month, same date type as snapshot_date and fee_date.
    txn["month"] = txn["txn_date"].dt.to_period("M").dt.to_timestamp()
    txn["signed_amount"] = txn["amount"].where(txn["txn_type"] == "Deposit", -txn["amount"])
    flow_monthly = txn.groupby(KEYS, as_index=False, dropna=False).agg(
        net_flows=("signed_amount", "sum"),
    )

    # d. Combine a, b and c; keep every row that appears in any of them.
    monthly = (
        snap_monthly
        .merge(fee_monthly, on=KEYS, how="outer")
        .merge(flow_monthly, on=KEYS, how="outer")
    )
    number_cols = ["ending_aum", "clients", "fees", "fee_basis", "net_flows"]
    monthly[number_cols] = monthly[number_cols].fillna(0)
    monthly["clients"] = monthly["clients"].astype(int)

    advisors = tables["dim_advisor"][["advisor_id", "advisor", "region"]]
    monthly = monthly.merge(advisors, on="advisor_id", how="left")
    # A client missing from dim_client, or an advisor missing from dim_advisor,
    # shows up as "Unknown" so its dollars stay in the totals and can be filtered.
    monthly[["client_tier", "advisor", "region"]] = (
        monthly[["client_tier", "advisor", "region"]].fillna("Unknown")
    )
    monthly["year"] = monthly["month"].dt.year

    columns = [
        "month", "year", "client_tier", "advisor_id", "advisor", "region",
        "ending_aum", "clients", "fees", "fee_basis", "net_flows",
    ]
    return monthly[columns].sort_values(KEYS).reset_index(drop=True)


# ---------------------------------------------------------------------------
# KPI functions. Each takes an already-filtered monthly table and returns
# one number.
# ---------------------------------------------------------------------------

def ending_aum(df):
    """AUM in the last month of df that has AUM above 0.

    AUM is a balance, so it is summed only within that one month,
    never across months. Returns 0 if there is no such month.
    """
    with_aum = df[df["ending_aum"] > 0]
    if with_aum.empty:
        return 0
    last_month = with_aum["month"].max()
    return df.loc[df["month"] == last_month, "ending_aum"].sum()


def total_fees(df):
    """Total fee dollars in df."""
    return df["fees"].sum()


def net_flows(df):
    """Deposits minus withdrawals in df."""
    return df["net_flows"].sum()


def effective_fee_rate_bps(df):
    """Annualized fee rate in basis points, recomputed from sums.

    fees x 12 x 10,000 / fee_basis. Monthly fees are annualized (x 12)
    and converted to basis points (x 10,000). Returns NaN if the fee
    basis is 0.
    """
    basis = df["fee_basis"].sum()
    if basis == 0:
        return float("nan")
    return df["fees"].sum() * 12 * 10_000 / basis


def money(x):
    """Format a dollar amount: $12.73B, $48.7M or $512K."""
    sign = "-" if x < 0 else ""
    x = abs(x)
    if x >= 1e9:
        return f"{sign}${x / 1e9:.2f}B"
    if x >= 1e6:
        return f"{sign}${x / 1e6:.1f}M"
    return f"{sign}${x / 1e3:.0f}K"
