"""Portfolio backtest of the multi-timeframe Supertrend + EMA strategy on the Nifty 50 (1-min data).

Per-stock signals (from super_ema_asianpaint_mtf.py), all on 15-min bars built from 1-min data:
    Entry : 1-hr Supertrend bullish AND 15-min LOW above 15-min EMA 20
            AND yesterday's daily close above daily EMA 50 (stock trend filter)
            AND market filter: yesterday's equal-weight Nifty-50 index above its daily EMA 50
    Exit  : trailing stop at 2 x daily ATR(14) below the highest high since entry
            (starts at entry - 2 x ATR, only ratchets up; re-entry only after the entry signal resets)
            [old exit, kept as an option: 1-hr Supertrend bearish AND 15-min HIGH below EMA 20]
Long only, positional (held overnight).

Portfolio rules (one shared pool of capital):
    max 10 open positions; size = min(10% of equity, 0.5% equity risk / stop distance)
    max 3 positions per sector; more signals than free slots -> ranked by % above daily EMA 50
    orders decided on a bar's close, filled at the next 15-min bar's open; 0.05% commission per side
Benchmark: buy & hold, equal weight across all 50 stocks from the first bar.
"""
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

import super_ema as se
import super_ema_asianpaint_mtf as m

warnings.filterwarnings("ignore")
pd.set_option("display.width", 220)

HERE = Path(__file__).parent
DATA_DIR = HERE.parent / "nifty50_1min"
CASH = 1_000_000
SECTOR = {
    "ADANIENT": "Conglomerate", "ADANIPORTS": "Infra", "APOLLOHOSP": "Healthcare",
    "ASIANPAINT": "Consumer", "AXISBANK": "Financials", "BAJAJ-AUTO": "Auto",
    "BAJAJFINSV": "Financials", "BAJFINANCE": "Financials", "BEL": "CapGoods",
    "BHARTIARTL": "Telecom", "BSE": "Financials", "CIPLA": "Healthcare", "COALINDIA": "Energy",
    "DRREDDY": "Healthcare", "EICHERMOT": "Auto", "ETERNAL": "ConsumerServices",
    "GRASIM": "Cement", "HCLTECH": "IT", "HDFCBANK": "Financials", "HDFCLIFE": "Financials",
    "HINDALCO": "Metals", "HINDUNILVR": "FMCG", "ICICIBANK": "Financials", "INDIGO": "Services",
    "INFY": "IT", "ITC": "FMCG", "JIOFIN": "Financials", "JSWSTEEL": "Metals",
    "KOTAKBANK": "Financials", "LT": "CapGoods", "M&M": "Auto", "MARUTI": "Auto",
    "MAXHEALTH": "Healthcare", "NESTLEIND": "FMCG", "NTPC": "Power", "ONGC": "Energy",
    "POWERGRID": "Power", "RELIANCE": "Energy", "SBILIFE": "Financials", "SBIN": "Financials",
    "SHRIRAMFIN": "Financials", "SUNPHARMA": "Healthcare", "TATACONSUM": "FMCG",
    "TATASTEEL": "Metals", "TCS": "IT", "TECHM": "IT", "TITAN": "Consumer", "TMPV": "Auto",
    "TRENT": "ConsumerServices", "ULTRACEMCO": "Cement",
}
DEFAULTS = dict(max_pos=10, max_weight=0.10, risk=0.005, atr_mult=2.0, sector_cap=3,
                market_filter=True, use_stop=True, comm=0.0005,
                exit_mode="none", trail=2.0, mkt_ema=50, rank="ema_dist",
                ema_period=20, st_period=10, st_mult=3.0, daily_ema=50)


# ---------------------------------------------------------------- data
def wilder_atr(d, n=14):
    pc = d.Close.shift(1)
    tr = pd.concat([d.High - d.Low, (d.High - pc).abs(), (d.Low - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def load_all(p):
    """Aligned 2-D arrays (bars x stocks) of prices and indicators, plus the daily closes."""
    frames, dailies = {}, {}
    for f in sorted(DATA_DIR.glob("*.parquet")):
        sym = f.stem.replace("-EQ", "")
        m.DATA = f
        df1 = m.load_1min()
        m15, _ = m.build(df1, p["st_period"], p["st_mult"])
        m15["EMA"] = se.ema(m15.Close.values, p["ema_period"])
        d = m.resample(df1, "1D")
        prev = pd.DataFrame({                              # yesterday's values, keyed by today's date
            "DUp": (d.Close > pd.Series(se.ema(d.Close.values, p["daily_ema"]), index=d.index)),
            "Score": d.Close / pd.Series(se.ema(d.Close.values, p["daily_ema"]), index=d.index) - 1,
            "ATR": wilder_atr(d),
            "Mom": d.Close / d.Close.shift(60) - 1,               # ~3-month momentum
        }).shift(1)
        prev.index = prev.index.date
        day = m15.index.date
        for c in prev:
            m15[c] = prev[c].reindex(day).values
        frames[sym], dailies[sym] = m15, d.Close
    idx = sorted(set().union(*(f.index for f in frames.values())))
    syms = list(frames)
    A = {c: np.column_stack([frames[s][c].reindex(idx).values for s in syms]).astype(float)
         for c in ["Open", "High", "Low", "Close", "EMA", "ST_1h", "DUp", "Score", "ATR", "Mom"]}
    A["Valid"] = ~np.isnan(A["Open"])
    A["CloseF"] = pd.DataFrame(A["Close"]).ffill().values          # for marking to market

    # market filter: equal-weight index of the 50 stocks vs its daily EMA, as of yesterday
    dc = pd.DataFrame(dailies)
    ew = (dc / dc.iloc[0]).mean(axis=1)
    for n in (20, 50):
        mkt = (ew > pd.Series(se.ema(ew.values, n), index=ew.index)).astype(float).shift(1)
        mkt.index = mkt.index.date
        A[f"Mkt{n}"] = mkt.reindex(pd.DatetimeIndex(idx).date).values
    return pd.DatetimeIndex(idx), syms, A, dc


# ---------------------------------------------------------------- portfolio simulation
def simulate(idx, syms, A, **kw):
    p = {**DEFAULTS, **kw}
    n_bar, n_sym = A["Close"].shape
    sect = np.array([SECTOR[s] for s in syms])
    cash = float(CASH)
    shares = np.zeros(n_sym)
    entry_px, stop_px, hh = np.full(n_sym, np.nan), np.full(n_sym, np.nan), np.full(n_sym, np.nan)
    entry_t = [None] * n_sym
    blocked = np.zeros(n_sym, bool)              # after a stop: wait for the entry signal to reset
    pend_exit = np.zeros(n_sym, bool)
    pend_entry = {}                              # sym index -> rupee allocation
    equity, n_open, trades, comm_paid = np.empty(n_bar), np.empty(n_bar), [], 0.0

    def close_pos(j, px, t, why):
        nonlocal cash, comm_paid
        c = shares[j] * px * p["comm"]
        cash += shares[j] * px - c
        comm_paid += c
        trades.append(dict(Symbol=syms[j], Sector=sect[j], EntryTime=entry_t[j], ExitTime=t,
                           EntryPrice=entry_px[j], ExitPrice=px, Shares=shares[j],
                           PnL=shares[j] * (px - entry_px[j]) - c - shares[j] * entry_px[j] * p["comm"],
                           ReturnPct=(px / entry_px[j] - 1) * 100, Exit=why))
        shares[j], entry_px[j], stop_px[j] = 0, np.nan, np.nan

    for i in range(n_bar):
        t, valid = idx[i], A["Valid"][i]
        o, h, l, c = A["Open"][i], A["High"][i], A["Low"][i], A["Close"][i]

        # 1) fill pending orders at this bar's open (exits first, freeing cash)
        for j in np.where(pend_exit & valid)[0]:
            close_pos(j, o[j], t, "signal")
            pend_exit[j] = False
        for j, alloc in list(pend_entry.items()):
            if not valid[j]:
                continue
            del pend_entry[j]
            qty = np.floor(min(alloc, cash / (1 + p["comm"])) / o[j])
            if qty <= 0:
                continue
            cost = qty * o[j]
            comm_paid += cost * p["comm"]
            cash -= cost * (1 + p["comm"])
            shares[j], entry_px[j], entry_t[j], hh[j] = qty, o[j], t, o[j]
            stop_px[j] = o[j] - p["atr_mult"] * A["ATR"][i, j] if p["use_stop"] else -np.inf

        # 2) stop-loss inside the bar (gap below the stop fills at the open)
        held = shares > 0
        for j in np.where(held & valid & (l <= stop_px))[0]:
            close_pos(j, min(o[j], stop_px[j]), t, "stop")
            blocked[j] = True
            pend_exit[j] = False

        # trailing stop: ratchet up from the highest high since entry (applies from the next bar)
        held = shares > 0
        if p["trail"]:
            hh = np.where(held & valid, np.fmax(hh, h), hh)
            stop_px = np.where(held, np.fmax(stop_px, hh - p["trail"] * A["ATR"][i]), stop_px)

        # 3) signals on this bar's close
        st, ema = A["ST_1h"][i], A["EMA"][i]
        long_sig = (st == 1) & (l > ema) & (A["DUp"][i] == 1) & valid
        if p["market_filter"]:
            long_sig &= A[f"Mkt{p['mkt_ema']}"][i] == 1
        blocked &= long_sig                      # signal reset -> unblock
        sig_exit = (st == -1) & (h < ema)
        exit_sig = {"signal": sig_exit, "st_flip": st == -1,
                    "daily": sig_exit | (A["DUp"][i] == 0),
                    "none": np.zeros(n_sym, bool)}[p["exit_mode"]] & held & valid
        pend_exit |= exit_sig

        eq = cash + np.nansum(shares * A["CloseF"][i])
        equity[i], n_open[i] = eq, held.sum()

        cand = np.where(long_sig & ~held & ~blocked)[0]
        cand = [j for j in cand if j not in pend_entry]
        if cand:
            staying = held & ~pend_exit
            slots = p["max_pos"] - staying.sum() - len(pend_entry)
            key = A["Mom"][i] if p["rank"] == "momentum" else A["Score"][i]
            key = np.where(np.isnan(key), A["Score"][i], key)        # momentum warm-up fallback
            cand.sort(key=lambda j: -np.nan_to_num(key[j], nan=-9))
            sec_count = pd.Series(sect[staying]).value_counts().to_dict()
            for j in pend_entry:
                sec_count[sect[j]] = sec_count.get(sect[j], 0) + 1
            for j in cand:
                if slots <= 0:
                    break
                if sec_count.get(sect[j], 0) >= p["sector_cap"]:
                    continue
                stop_dist = p["atr_mult"] * A["ATR"][i, j] / c[j]
                if not np.isfinite(stop_dist) or stop_dist <= 0:
                    continue
                w = min(p["max_weight"], p["risk"] / stop_dist) if p["use_stop"] else p["max_weight"]
                pend_entry[j] = w * eq
                sec_count[sect[j]] = sec_count.get(sect[j], 0) + 1
                slots -= 1

    # close whatever is open at the last close
    for j in np.where(shares > 0)[0]:
        close_pos(j, A["CloseF"][-1, j], idx[-1], "end")
    equity[-1] = cash
    return pd.Series(equity, idx), pd.Series(n_open, idx), pd.DataFrame(trades), comm_paid


def buy_and_hold(idx, A, comm=0.0005):
    first_open = np.array([A["Open"][np.argmax(A["Valid"][:, j]), j] for j in range(A["Open"].shape[1])])
    qty = CASH / len(first_open) / first_open * (1 - comm)
    return pd.Series(A["CloseF"] @ qty, idx)


def stats(eq, trades=None, n_open=None, comm=None):
    daily = eq.resample("1D").last().dropna()
    r = daily.pct_change().dropna()
    mid = daily.index[len(daily) // 2]
    out = {"Return %": (eq.iloc[-1] / CASH - 1) * 100,
           "H1 %": (daily[:mid].iloc[-1] / CASH - 1) * 100,
           "H2 %": (daily.iloc[-1] / daily[:mid].iloc[-1] - 1) * 100,
           "Max DD %": (daily / daily.cummax() - 1).min() * 100,
           "Vol %": r.std() * np.sqrt(252) * 100,
           "Sharpe": r.mean() / r.std() * np.sqrt(252)}
    if trades is not None:
        out.update({"Trades": len(trades), "Win %": (trades.PnL > 0).mean() * 100,
                    "Profit factor": trades.PnL[trades.PnL > 0].sum() / -trades.PnL[trades.PnL < 0].sum(),
                    "Avg positions": n_open.mean(), "Commission ₹": comm})
    return out


VARIANTS = {
    "portfolio (all rules)":       {},
    "old exit (signal + 2xATR SL)": dict(exit_mode="signal", trail=None),
    "no market filter":             dict(market_filter=False),
    "cost 0.10%/side":              dict(comm=0.001),
}

if __name__ == "__main__":
    idx, syms, A, dc = load_all(DEFAULTS)
    print(f"{len(syms)} stocks, {len(idx):,} 15-min bars, {idx[0]} -> {idx[-1]}, capital ₹{CASH:,}\n")

    bh = buy_and_hold(idx, A)
    rows, curves = {"buy & hold (equal weight)": stats(bh)}, {"Buy_and_hold": bh}
    for name, kw in VARIANTS.items():
        eq, n_open, tr, comm = simulate(idx, syms, A, **kw)
        rows[name] = stats(eq, tr, n_open, comm)
        if name == "portfolio (all rules)":
            main_tr, main_open, curves["Strategy"] = tr, n_open, eq
    print(pd.DataFrame(rows).T.round(2).to_string())

    print("\nMain portfolio: exits by reason ->", main_tr.Exit.value_counts().to_dict())
    print(f"Time fully in cash: {(main_open == 0).mean() * 100:.0f}% of bars;"
          f" max positions held: {int(main_open.max())}")
    print("\nP&L by sector (main):")
    print(main_tr.groupby("Sector").PnL.agg(["count", "sum"]).sort_values("sum").round(0).to_string())

    daily = pd.DataFrame(curves).resample("1D").last().dropna().round(0)
    daily["Positions"] = main_open.resample("1D").last().dropna()
    daily.index.name = "date"
    daily.to_csv(HERE / "portfolio_super_ema_equity.csv")
    main_tr.to_csv(HERE / "portfolio_super_ema_trades.csv", index=False)
    print(f"\nSaved daily equity -> portfolio_super_ema_equity.csv, trades -> portfolio_super_ema_trades.csv")
