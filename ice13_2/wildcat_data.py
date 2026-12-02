"""Data layer for the Wildcat Wealth Streamlit dashboard.

This step contains two functions:
    load_tables()          -> reads the CSV files into pandas DataFrames
    build_monthly(tables)  -> one row per month x client_tier x advisor_id

Business rule: AUM is a balance. It may be summed across clients within one
month, but never across months.
"""

from pathlib import Path

import pandas as pd

# Folder holding the CSVs: data/wildcat, next to this file.
# Built from this file's own location, so it works on any computer.
DATA_DIR = Path(__file__).resolve().parent / "data" / "wildcat"

# Columns to read as dates, per table.
DATE_COLUMNS = {
    "fact_portfolio_snapshot": ["snapshot_date"],
    "fact_fees": ["fee_date"],
    "fact_transactions": ["txn_date"],
}

TABLE_NAMES = [
    "dim_client",
    "dim_advisor",
    "fact_portfolio_snapshot",
    "fact_fees",
    "fact_transactions",
]

KEYS = ["month", "client_tier", "advisor_id"]


def load_tables():
    """Read the five CSV files and return them in a dictionary.

    Keys are the file names without '.csv', e.g. tables["dim_client"].
    """
    tables = {}
    for name in TABLE_NAMES:
        tables[name] = pd.read_csv(
            DATA_DIR / f"{name}.csv",
            parse_dates=DATE_COLUMNS.get(name, False),
        )

    advisors = tables["dim_advisor"]
    advisors["advisor"] = advisors["first_name"] + " " + advisors["last_name"]
    return tables


def build_monthly(tables):
    """Return one row per month x client_tier x advisor_id."""
    client_tier = tables["dim_client"][["client_id", "client_tier"]]

    # a. Snapshots: ending AUM and number of clients.
    snap = tables["fact_portfolio_snapshot"].merge(client_tier, on="client_id", how="left")
    snap["month"] = snap["snapshot_date"]
    snap_monthly = snap.groupby(KEYS, as_index=False).agg(
        ending_aum=("aum", "sum"),          # summed across clients in ONE month only
        clients=("client_id", "nunique"),
    )

    # b. Fees: fees charged and the AUM they were charged on.
    fees = tables["fact_fees"].merge(client_tier, on="client_id", how="left")
    fees["month"] = fees["fee_date"]
    fee_monthly = fees.groupby(KEYS, as_index=False).agg(
        fees=("amount", "sum"),
        fee_basis=("aum_basis", "sum"),
    )

    # c. Transactions: net flows = deposits minus withdrawals.
    txns = tables["fact_transactions"]
    txns = txns[txns["txn_type"].isin(["Deposit", "Withdrawal"])].copy()
    txns = txns.merge(client_tier, on="client_id", how="left")
    # First day of the month, as a datetime like snapshot_date and fee_date.
    txns["month"] = txns["txn_date"].dt.to_period("M").dt.to_timestamp()
    txns["signed_amount"] = txns["amount"].where(
        txns["txn_type"] == "Deposit", -txns["amount"]
    )
    flow_monthly = txns.groupby(KEYS, as_index=False).agg(
        net_flows=("signed_amount", "sum"),
    )

    # d. Combine: keep a row if it appears in any of the three tables.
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
    """Total AUM in the last month that has AUM above 0.

    AUM is a balance, so only one month is summed - never several months.
    """
    with_aum = df[df["ending_aum"] > 0]
    if with_aum.empty:
        return 0
    last_month = with_aum["month"].max()
    return df.loc[df["month"] == last_month, "ending_aum"].sum()


def total_fees(df):
    """Sum of fees charged."""
    return df["fees"].sum()


def net_flows(df):
    """Sum of net flows (deposits minus withdrawals)."""
    return df["net_flows"].sum()


def effective_fee_rate_bps(df):
    """Annualized fee rate in basis points, recomputed from sums.

    fees x 12 x 10,000 / fee_basis. Fees are monthly, so x 12 annualizes;
    x 10,000 converts to basis points. Never averages per-row rates.
    """
    basis = df["fee_basis"].sum()
    if basis == 0:
        return float("nan")
    return df["fees"].sum() * 12 * 10_000 / basis


def money(x):
    """Format a dollar amount as $12.73B, $48.7M or $512K."""
    sign = "-" if x < 0 else ""
    x = abs(x)
    if x >= 1e9:
        return f"{sign}${x / 1e9:.2f}B"
    if x >= 1e6:
        return f"{sign}${x / 1e6:.1f}M"
    return f"{sign}${x / 1e3:.0f}K"


if __name__ == "__main__":
    # Quick check: run `python wildcat_data.py` to preview the result.
    result = build_monthly(load_tables())
    print(result.head())
    
    print(result.shape)
