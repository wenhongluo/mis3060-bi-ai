"""Final Trades data layer (MIS3060 Week 14).

2025 CNBC Halftime Report "Final Trades" picks + daily prices -> long-term returns on $1,000 per
mention vs SPY, a holding-period curve, and a "follow the picks" portfolio over time.
"""
from pathlib import Path
import os
import pandas as pd

DATA_DIR = Path(os.environ.get("FT_DATA_DIR", Path(__file__).parent / "data"))
TRADES_FILE = "final_trades_2025.csv"     # instructor-provided: episode_date, guest, ticker, company
SNAPSHOT_FILE = "prices_snapshot.csv"     # built by build_market_snapshot.py: date, ticker, close
BENCH = "SPY"
STAKE = 1_000.0
PRICE_START = "2024-12-31"                # prices are needed from just before the first 2025 episode

# Holding periods in trading days (about 21 trading days per month)
HORIZONS = {
    "3 months (63 trading days)": 63,
    "6 months (126 trading days)": 126,
    "12 months (252 trading days)": 252,
    "To latest close": None,
}
CURVE_DAYS = (63, 126, 189, 252)          # 3, 6, 9 and 12 months


def load_trades(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    t = pd.read_csv(Path(data_dir) / TRADES_FILE, parse_dates=["episode_date"])
    t["ticker"] = t["ticker"].str.strip().str.upper()
    t["mention_id"] = range(1, len(t) + 1)
    return t


def load_snapshot(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    p = pd.read_csv(Path(data_dir) / SNAPSHOT_FILE, parse_dates=["date"])
    return p[["date", "ticker", "close"]]


def download_prices(tickers, start, end) -> pd.DataFrame:
    """Live adjusted closes from Yahoo Finance via yfinance, in long format. Raises on failure."""
    import logging
    import yfinance as yf
    logging.getLogger("yfinance").setLevel(logging.CRITICAL)      # silence per-ticker error spam
    tickers = sorted(set(tickers))
    raw = yf.download(tickers, start=start, end=end, auto_adjust=True, progress=False)
    close = raw["Close"] if isinstance(raw.columns, pd.MultiIndex) else raw[["Close"]].rename(columns={"Close": tickers[0]})
    long = close.reset_index().melt(id_vars="Date", var_name="ticker", value_name="close").dropna()
    long = long.rename(columns={"Date": "date"})
    if long.empty:
        raise RuntimeError("yfinance returned no data")
    return long


def get_prices(tickers, start, end, live: bool = False, data_dir: Path = DATA_DIR):
    """Try live data if asked; fall back to the committed snapshot. Returns (prices, source).
    Live is used only if every ticker that is in the snapshot also came back live."""
    snap = load_snapshot(data_dir)
    snap = snap[snap["ticker"].isin(set(tickers))]
    if live:
        try:
            live_prices = download_prices(tickers, start, end)
            if set(snap["ticker"]) <= set(live_prices["ticker"]):
                return live_prices, "live (Yahoo Finance)"
        except Exception:
            pass
    return snap, "snapshot CSV"


def price_table(prices: pd.DataFrame) -> pd.DataFrame:
    """Prices pivoted wide: one row per trading day, one column per ticker."""
    return prices.pivot_table(index="date", columns="ticker", values="close").sort_index()


def mention_returns(trades: pd.DataFrame, prices: pd.DataFrame, horizon_days) -> pd.DataFrame:
    """TODO (ICE 14 Task 3, with Claude): one row per mention with mention_id, episode_date, guest, ticker,
    company, entry_date, exit_date, trading_days, return, spy_return, excess, pnl ($1,000 stake) and beat_spy.
    Entry = close on the episode date or the next trading day; exit = horizon_days trading days later,
    or the latest close when horizon_days is None. SPY over the same two dates is the benchmark.
    Skip mentions whose holding period has not been reached yet or whose prices are missing."""
    columns = ["mention_id", "episode_date", "guest", "ticker", "company", "entry_date", "exit_date",
               "trading_days", "return", "spy_return", "excess", "pnl", "beat_spy"]

    # Grid of prices: one row per trading day, one column per ticker.
    table = price_table(prices)
    days = table.index                     # the list of trading days, in order
    last_pos = len(days) - 1               # position of the latest trading day

    rows = []
    for _, m in trades.iterrows():         # look at one mention at a time
        ticker = m["ticker"]
        if ticker not in table.columns or BENCH not in table.columns:
            continue                       # no prices for this ticker at all -> skip

        # Buying day: the first trading day on or after the episode date.
        entry_pos = days.searchsorted(m["episode_date"])
        if entry_pos > last_pos:
            continue                       # episode is after the last price date -> skip

        # Selling day: horizon_days rows later, or the latest row if horizon_days is None.
        exit_pos = last_pos if horizon_days is None else entry_pos + horizon_days
        if exit_pos > last_pos:
            continue                       # selling day has not happened yet -> skip

        entry_date, exit_date = days[entry_pos], days[exit_pos]
        buy, sell = table.at[entry_date, ticker], table.at[exit_date, ticker]
        spy_buy, spy_sell = table.at[entry_date, BENCH], table.at[exit_date, BENCH]
        if pd.isna(buy) or pd.isna(sell) or pd.isna(spy_buy) or pd.isna(spy_sell):
            continue                       # a price is missing on one of the two days -> skip

        ret = sell / buy - 1               # e.g. 0.10 means +10%
        spy_ret = spy_sell / spy_buy - 1
        rows.append({
            "mention_id": m["mention_id"], "episode_date": m["episode_date"], "guest": m["guest"],
            "ticker": ticker, "company": m["company"],
            "entry_date": entry_date, "exit_date": exit_date, "trading_days": exit_pos - entry_pos,
            "return": ret, "spy_return": spy_ret, "excess": ret - spy_ret,
            "pnl": STAKE * ret, "beat_spy": bool(ret > spy_ret),
        })

    return pd.DataFrame(rows, columns=columns)


def summary(r: pd.DataFrame) -> dict:
    """TODO (Task 3): dictionary with mentions, avg_return, avg_spy_return, avg_excess,
    hit_rate (share that beat SPY) and pnl (sum). Handle an empty table."""
    if r is None or len(r) == 0:           # nothing to summarize: averages are blank, totals are zero
        return {"mentions": 0, "avg_return": None, "avg_spy_return": None,
                "avg_excess": None, "hit_rate": None, "pnl": 0.0}
    return {
        "mentions": len(r),
        "avg_return": float(r["return"].mean()),
        "avg_spy_return": float(r["spy_return"].mean()),
        "avg_excess": float(r["excess"].mean()),
        "hit_rate": float(r["beat_spy"].mean()),   # True counts as 1, False as 0 -> share that beat SPY
        "pnl": float(r["pnl"].sum()),
    }


def holding_curve(trades: pd.DataFrame, prices: pd.DataFrame, days=CURVE_DAYS) -> pd.DataFrame:
    """TODO (Task 4): average return, SPY return, excess and hit rate after each holding period in
    `days` (3, 6, 9, 12 months), using the SAME mentions at every point: only those that have reached the
    longest period. One row per period with months, trading_days and the summary() values."""
    # Step 1: returns for every holding period, using mention_returns() from above.
    results = {d: mention_returns(trades, prices, d) for d in days}

    # Step 2: keep only mentions that appear at EVERY period (so the longest one is reached).
    common_ids = set(trades["mention_id"])
    for r in results.values():
        common_ids &= set(r["mention_id"])     # "&=" keeps only ids found in both sets

    # Step 3: one summary row per period, all built from the same mentions.
    rows = []
    for d in days:
        r = results[d]
        same = r[r["mention_id"].isin(common_ids)]
        rows.append({"months": d // 21, "trading_days": d, **summary(same)})
    return pd.DataFrame(rows)


def portfolio_curve(trades: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    """TODO (Task 4): 'follow the picks'. $1,000 invested in every mention at its entry close and never
    sold, vs the same dollars put into SPY on the same dates. One row per trading day from the first
    entry: date, invested, picks_value, spy_value. An entry needs a real price that day; a ticker that
    stops trading later is carried at its last price."""
    table = price_table(prices)            # real prices (blank where a ticker did not trade)
    filled = table.ffill()                 # blanks after the last real price are filled with that price
    days = table.index
    if BENCH not in table.columns:
        return pd.DataFrame(columns=["date", "invested", "picks_value", "spy_value"])

    # Running totals for every trading day, starting at zero.
    invested = pd.Series(0.0, index=days)
    picks_value = pd.Series(0.0, index=days)
    spy_value = pd.Series(0.0, index=days)
    first_entry = None

    for _, m in trades.iterrows():
        ticker = m["ticker"]
        if ticker not in table.columns:
            continue                       # no prices for this ticker -> cannot buy it
        pos = days.searchsorted(m["episode_date"])   # first trading day on/after the episode
        if pos >= len(days):
            continue
        entry_date = days[pos]
        buy, spy_buy = table.at[entry_date, ticker], table.at[entry_date, BENCH]
        if pd.isna(buy) or pd.isna(spy_buy):
            continue                       # needs a REAL price on the entry day

        shares = STAKE / buy               # how many shares $1,000 buys
        spy_shares = STAKE / spy_buy       # how many SPY shares the same $1,000 buys
        held = days >= entry_date          # True on the entry day and every day after
        invested[held] += STAKE
        picks_value[held] += shares * filled.loc[held, ticker]
        spy_value[held] += spy_shares * filled.loc[held, BENCH]
        first_entry = entry_date if first_entry is None else min(first_entry, entry_date)

    if first_entry is None:                # nothing could be bought
        return pd.DataFrame(columns=["date", "invested", "picks_value", "spy_value"])

    out = pd.DataFrame({"invested": invested, "picks_value": picks_value, "spy_value": spy_value})
    out = out[out.index >= first_entry]    # start on the first entry day
    return out.rename_axis("date").reset_index()
