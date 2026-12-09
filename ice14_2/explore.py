"""Quick look at the ICE 14 data: picks (trades) and the price snapshot."""
from market import load_trades, load_snapshot

trades = load_trades()
prices = load_snapshot()

print("=== Final Trades (picks) ===")
print("Number of mentions:         ", len(trades))
print("Number of different tickers:", trades["ticker"].nunique())
print("Number of different analysts:", trades["guest"].nunique())
print("First episode date:         ", trades["episode_date"].min().date())
print("Last episode date:          ", trades["episode_date"].max().date())

print()
print("=== Price snapshot ===")
print("First price date:", prices["date"].min().date())
print("Last price date: ", prices["date"].max().date())

print()
print("=== Top 5 most-mentioned tickers ===")
print(trades["ticker"].value_counts().head(5).to_string())

print()
print("=== Top 5 analysts by number of mentions ===")
print(trades["guest"].value_counts().head(5).to_string())
