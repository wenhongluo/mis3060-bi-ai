"""Check mention_returns() and summary() in market.py."""
import pandas as pd
from market import load_trades, load_snapshot, mention_returns, summary

trades = load_trades()
prices = load_snapshot()
total = len(trades)

# 1) Summary and number of skipped mentions for each holding period
for horizon in [63, 126, 252, None]:
    r = mention_returns(trades, prices, horizon)
    s = summary(r)
    label = "latest close" if horizon is None else f"{horizon} trading days"
    print(f"=== Holding period: {label} ===")
    for key, value in s.items():
        print(f"  {key:15} {value}")
    print(f"  skipped         {total - len(r)} of {total}")
    print()

# 2) The 126-day rows for two specific mentions
r126 = mention_returns(trades, prices, 126)
checks = [("HOOD", "2025-01-03"), ("AMZN", "2025-07-17")]
pd.set_option("display.width", 200)
pd.set_option("display.max_columns", None)
print("=== 126-day rows for the two check mentions ===")
for ticker, date in checks:
    row = r126[(r126["ticker"] == ticker) & (r126["episode_date"] == pd.Timestamp(date))]
    if row.empty:
        print(f"{ticker} on {date}: not in the 126-day table (skipped or not found)")
    else:
        print(row.T.to_string(header=False))   # .T turns the row sideways so it is easy to read
    print()

# 3) Holding-period curve: same mentions at 3, 6, 9 and 12 months
from market import holding_curve, portfolio_curve
print("=== holding_curve() ===")
print(holding_curve(trades, prices).to_string(index=False))
print()

# 4) "Follow the picks" portfolio: first and last day
pc = portfolio_curve(trades, prices)
print("=== portfolio_curve(): first and last rows ===")
print(pd.concat([pc.head(1), pc.tail(1)]).to_string(index=False, float_format="{:,.2f}".format))
