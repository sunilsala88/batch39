"""Plot portfolio equity vs equal-weight buy & hold, with drawdowns and open positions."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

HERE = Path(__file__).parent
d = pd.read_csv(HERE / "portfolio_super_ema_equity.csv", index_col=0, parse_dates=True)
eq = d[["Strategy", "Buy_and_hold"]] / 1_000_000 * 100 - 100        # % return from start
dd = (d[["Strategy", "Buy_and_hold"]] / d[["Strategy", "Buy_and_hold"]].cummax() - 1) * 100
C = {"Strategy": "#2563eb", "Buy_and_hold": "#9ca3af"}
L = {"Strategy": "Strategy portfolio", "Buy_and_hold": "Buy & hold (equal weight)"}

fig, (a1, a2, a3) = plt.subplots(3, 1, figsize=(12, 9), sharex=True,
                                 gridspec_kw={"height_ratios": [3, 1.3, 1]})
for c in eq:
    a1.plot(eq.index, eq[c], color=C[c], lw=2 if c == "Strategy" else 1.6,
            label=f"{L[c]}  ({eq[c].iloc[-1]:+.1f}%)")
    a2.fill_between(dd.index, dd[c], 0, color=C[c], alpha=0.35 if c == "Strategy" else 0.25,
                    label=f"{L[c]}  (max {dd[c].min():.1f}%)")
cash = d.Positions == 0
a1.fill_between(d.index, eq.min().min() - 1, eq.max().max() + 1, where=cash, color="#fde68a",
                alpha=0.35, step="post", label="Strategy fully in cash")
a1.axhline(0, color="#374151", lw=0.8)
a1.set_ylim(eq.min().min() - 1, eq.max().max() + 1)
a1.set_ylabel("Return from start (%)")
a1.set_title("Nifty 50 portfolio: Supertrend (1h) + EMA (15m) entry, 2×ATR trailing stop  vs  buy & hold  (₹10 lakh start)")
a1.legend(loc="upper left", frameon=False)
a2.set_ylabel("Drawdown (%)")
a2.legend(loc="lower left", frameon=False)
a3.step(d.index, d.Positions, where="post", color=C["Strategy"])
a3.set_ylabel("Open positions")
a3.set_ylim(0, 10.5)
for a in (a1, a2, a3):
    a.grid(alpha=0.25)
    a.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
out = HERE / "portfolio_super_ema_equity.png"
fig.savefig(out, dpi=130)
print("saved", out)
