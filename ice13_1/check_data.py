"""Quick check of the monthly table built by wildcat_data.py.

Run from the ice13_1 folder:  python check_data.py
"""

from wildcat_data import (
    load_tables, build_monthly,
    ending_aum, total_fees, net_flows, effective_fee_rate_bps, money,
)

KEYS = ["month", "client_tier", "advisor_id"]

tables = load_tables()
monthly = build_monthly(tables)

# (1) Size of the table
rows, cols = monthly.shape
print(f"(1) Rows: {rows:,}   Columns: {cols}")

# (2) Column names
print("(2) Columns:", ", ".join(monthly.columns))

# (3) First five rows (to_string shows every column side by side)
print("(3) First five rows:")
print(monthly.head(5).to_string())

# (4) Date range
print(f"(4) First month: {monthly['month'].min():%Y-%m-%d}   "
      f"Last month: {monthly['month'].max():%Y-%m-%d}")

# (5) Rows that share month + client_tier + advisor_id with another row
duplicates = monthly.duplicated(subset=KEYS, keep=False).sum()
print(f"(5) Duplicate month/client_tier/advisor_id rows: {duplicates}")

# (6) Empty (missing) values anywhere in the table
missing = monthly.isna().sum().sum()
print(f"(6) Missing values: {missing}")

# KPIs for 2024 (all tiers, all regions)
year_2024 = monthly[monthly["year"] == 2024]
print("\nKPIs for 2024 (all tiers, all regions):")
print(f"  Ending AUM:         {money(ending_aum(year_2024))}")
print(f"  Total fees:         {money(total_fees(year_2024))}")
print(f"  Net flows:          {money(net_flows(year_2024))}")
print(f"  Effective fee rate: {effective_fee_rate_bps(year_2024):.1f} bps")
