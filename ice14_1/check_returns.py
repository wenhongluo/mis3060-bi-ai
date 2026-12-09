"""Check mention_returns() and summary() (MIS3060 ICE 14, Task 3).

Run from the ice14 folder:  .venv\\Scripts\\python check_returns.py
"""
import pandas as pd
from market import load_trades, load_snapshot, mention_returns, summary, holding_curve, portfolio_curve

trades = load_trades()
prices = load_snapshot()
total = len(trades)

# 1) Summary and number skipped for each holding period
for horizon in [63, 126, 252, None]:
    r = mention_returns(trades, prices, horizon)
    s = summary(r)
    label = f"{horizon} trading days" if horizon else "To latest close"
    print(f"=== {label} ===")
    print(f"  mentions used:  {s['mentions']} of {total}   (skipped: {total - s['mentions']})")
    print(f"  avg return:     {s['avg_return']:.2%}")
    print(f"  avg SPY return: {s['avg_spy_return']:.2%}")
    print(f"  avg excess:     {s['avg_excess']:.2%}")
    print(f"  hit rate:       {s['hit_rate']:.1%}")
    print(f"  total P&L:      ${s['pnl']:,.2f}")
    print()

# 2) The 126-day rows for two specific mentions
r126 = mention_returns(trades, prices, 126)
checks = [("HOOD", "2025-01-03"), ("AMZN", "2025-07-17")]
pd.set_option("display.width", 200)
pd.set_option("display.max_columns", None)
for ticker, date in checks:
    row = r126[(r126["ticker"] == ticker) & (r126["episode_date"] == pd.Timestamp(date))]
    print(f"=== 126-day row for {ticker} on {date} ===")
    if row.empty:
        print("  (not found - skipped or not in the picks file)")
    else:
        print(row.T.to_string(header=False))   # .T shows one field per line
    print()

# 3) Holding-period curve (same mentions at every point)
print("=== holding_curve() ===")
hc = holding_curve(trades, prices)
print(hc.to_string(index=False, formatters={
    "avg_return": "{:.2%}".format, "avg_spy_return": "{:.2%}".format,
    "avg_excess": "{:.2%}".format, "hit_rate": "{:.1%}".format, "pnl": "${:,.2f}".format}))
print()

# 4) Follow-the-picks portfolio: first and last day
print("=== portfolio_curve(): first and last rows ===")
pc = portfolio_curve(trades, prices)
money = "${:,.2f}".format
print(pc.iloc[[0, -1]].to_string(index=False, formatters={
    "invested": money, "picks_value": money, "spy_value": money}))
