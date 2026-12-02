"""Quick checks on the monthly table built by wildcat_data.py.

Run from the ice13 folder:  python check_data.py
"""

import pandas as pd

from wildcat_data import (
    build_monthly,
    effective_fee_rate_bps,
    ending_aum,
    load_tables,
    money,
    net_flows,
    total_fees,
)

# Show every column when printing, instead of hiding some behind "..."
pd.set_option("display.max_columns", None)
pd.set_option("display.width", 200)

monthly = build_monthly(load_tables())

# 1. Size of the table
rows, cols = monthly.shape
print(f"1. Rows: {rows:,}   Columns: {cols}")

# 2. Column names
print("\n2. Columns:", ", ".join(monthly.columns))

# 3. First five rows
print("\n3. First five rows:")
print(monthly.head())

# 4. Date range
first = monthly["month"].min().strftime("%Y-%m-%d")
last = monthly["month"].max().strftime("%Y-%m-%d")
print(f"\n4. First month: {first}   Last month: {last}")

# 5. Duplicate keys: rows that share month + client_tier + advisor_id with another row
keys = ["month", "client_tier", "advisor_id"]
dupes = monthly.duplicated(subset=keys, keep=False).sum()
print(f"\n5. Rows sharing month, client_tier and advisor_id with another row: {dupes}")

# 6. Missing values
missing = monthly.isna().sum().sum()
print(f"\n6. Missing (empty) values in the whole table: {missing}")

# 7. KPIs for 2024 (all tiers, all regions)
df_2024 = monthly[monthly["year"] == 2024]
print("\n7. KPIs for 2024 (all tiers, all regions):")
print(f"   Ending AUM:         {money(ending_aum(df_2024))}")
print(f"   Total fees:         {money(total_fees(df_2024))}")
print(f"   Net flows:          {money(net_flows(df_2024))}")
print(f"   Effective fee rate: {effective_fee_rate_bps(df_2024):.1f} bps")
