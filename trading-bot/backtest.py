#!/usr/bin/env python3
"""Backtest the opening-range breakout (ORB) rule from the day-trader skill pack.

The rule is the pack's own (trader-entry + trader-exit), long only:
  * opening range = the 5-minute bars that start in the first OR minutes after 9:30 ET
  * entry  = close of the first completed bar after the range that CLOSES above the range high,
             only if that bar ends between 9:45 and 15:30 ET
  * stop   = range midpoint ("mid") or range low ("low"), rounded down to the cent
  * target = entry + R * (entry - stop)
  * flat   = sell at the open of the 15:55 bar if neither stop nor target was hit

Conservative fills: if one bar touches both the stop and the target, the stop counts.
A bar that opens past the stop fills at its open (a gap). Costs are charged per side.

Every trade, and a baseline that buys at the same moment of each day WITHOUT the
breakout condition, is reported in R (multiples of the money at risk).

Data: Yahoo chart JSON files (range=60d, interval=5m), one per ticker, in data/.
Standard-library Python only.
"""
import argparse
import datetime as dt
import gzip
import json
import math
import os
import random
import statistics
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
OPEN = dt.time(9, 30)


def load_bars(path):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt") as f:
        doc = json.load(f)
    res = doc["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    bars = []
    for i, ts in enumerate(res.get("timestamp") or []):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        if None in (o, h, l, c):
            continue
        t = dt.datetime.fromtimestamp(ts, NY)
        bars.append((t, o, h, l, c, q["volume"][i] or 0))
    return bars


def sessions(bars):
    """Full regular sessions only: 78 five-minute bars, 9:30 to 15:55 starts."""
    days = {}
    for b in bars:
        t = b[0].time()
        if OPEN <= t < dt.time(16, 0):
            days.setdefault(b[0].date(), []).append(b)
    full = {}
    for d, bs in days.items():
        bs.sort()
        if len(bs) == 78 and bs[0][0].time() == OPEN and bs[-1][0].time() == dt.time(15, 55):
            full[d] = bs
    return full


def minutes(t):
    return (t.hour * 60 + t.minute) - (9 * 60 + 30)


def walk(bs, start, entry, stop, target, cost):
    """Walk bars from index start; return (exit_price, reason)."""
    for b in bs[start:]:
        t, o, h, l, c, _ = b
        if t.time() >= dt.time(15, 55):
            return o, "flat"
        if o <= stop:
            return o, "stop"
        if l <= stop:
            return stop, "stop"
        if o >= target:
            return o, "target"
        if h >= target:
            return target, "target"
    return bs[-1][4], "close"


def trade(bs, i, or_high, or_low, cfg, risk_size=None):
    """Enter at the close of bar i. risk_size: a fixed stop distance (baseline) instead of the range."""
    entry = bs[i][4] * (1 + cfg["cost"])
    if risk_size is not None:
        raw_stop = entry - risk_size
    else:
        raw_stop = (or_high + or_low) / 2 if cfg["stop"] == "mid" else or_low
    stop = math.floor(raw_stop * 100) / 100
    risk = entry - stop
    if risk <= 0.01 or risk / entry < 0.001:  # stop too tight to survive the spread
        return None
    target = entry + cfg["r"] * risk
    px, why = walk(bs, i + 1, entry, stop, target, cfg["cost"])
    px = px * (1 - cfg["cost"])
    return {"date": bs[i][0].date().isoformat(), "time": bs[i][0].strftime("%H:%M"),
            "entry": round(entry, 4), "stop": stop, "target": round(target, 4),
            "exit": round(px, 4), "why": why, "R": (px - entry) / risk}


def orb_day(bs, cfg, baseline=False):
    n_or = cfg["or_min"] // 5
    rng = bs[:n_or]
    or_high = max(b[2] for b in rng)
    or_low = min(b[3] for b in rng)
    eligible = [i for i in range(n_or, len(bs))
                if dt.time(9, 45) <= (bs[i][0] + dt.timedelta(minutes=5)).time() <= dt.time(15, 30)]
    if baseline:
        # random entry time, no breakout condition, stop as far away as an ORB stop would be
        i = random.Random("%s%s" % (bs[0][0].date(), bs[0][1])).choice(eligible)
        size = (or_high - or_low) / 2 if cfg["stop"] == "mid" else (or_high - or_low)
        return trade(bs, i, or_high, or_low, cfg, risk_size=size)
    for i in eligible:
        if bs[i][4] > or_high:
            return trade(bs, i, or_high, or_low, cfg)
    return None


def stats(rs, seed=19, boots=5000):
    n = len(rs)
    if n == 0:
        return {"n": 0}
    wins = [r for r in rs if r > 0]
    losses = [r for r in rs if r <= 0]
    mean = statistics.fmean(rs)
    sd = statistics.pstdev(rs) if n > 1 else 0.0
    rnd = random.Random(seed)
    means = sorted(statistics.fmean(rnd.choices(rs, k=n)) for _ in range(boots))
    eq, peak, dd = 0.0, 0.0, 0.0
    for r in rs:
        eq += r
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    pf = sum(wins) / -sum(losses) if losses and sum(losses) < 0 else float("inf")
    return {"n": n, "win_rate": len(wins) / n, "avg_R": mean,
            "ci95": (means[int(0.025 * boots)], means[int(0.975 * boots)]),
            "t": mean / (sd / math.sqrt(n)) if sd > 0 else 0.0,
            "profit_factor": pf, "total_R": sum(rs), "max_dd_R": dd}


def run(universe, cfg, days_filter=None, baseline=False):
    trades = []
    for sym, days in universe.items():
        for d in sorted(days):
            if days_filter and not days_filter(d):
                continue
            t = orb_day(days[d], cfg, baseline)
            if t:
                t["symbol"] = sym
                trades.append(t)
    trades.sort(key=lambda t: (t["date"], t["time"], t["symbol"]))
    return trades


def fmt(s):
    if s["n"] == 0:
        return "n=0"
    lo, hi = s["ci95"]
    return ("n={n:5d}  win {w:5.1f}%  avg {a:+.3f}R  95%CI [{lo:+.3f},{hi:+.3f}]  t={t:+.2f}  "
            "PF {pf:.2f}  total {tot:+.1f}R  maxDD {dd:.1f}R").format(
        n=s["n"], w=100 * s["win_rate"], a=s["avg_R"], lo=lo, hi=hi, t=s["t"],
        pf=s["profit_factor"], tot=s["total_R"], dd=s["max_dd_R"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(os.path.dirname(__file__), "data"))
    ap.add_argument("--cost-bps", type=float, default=2.0, help="cost per side, basis points")
    ap.add_argument("--out", default=None, help="write a JSON report here")
    a = ap.parse_args()

    universe = {}
    for f in sorted(os.listdir(a.data)):
        if f.endswith((".json", ".json.gz")):
            try:
                s = sessions(load_bars(os.path.join(a.data, f)))
            except (KeyError, IndexError, TypeError, ValueError):
                continue
            if s:
                universe[f.split(".")[0]] = s
    all_days = sorted({d for s in universe.values() for d in s})
    print("tickers %d, sessions %d, days %s .. %s" % (
        len(universe), sum(len(s) for s in universe.values()), all_days[0], all_days[-1]))
    cost = a.cost_bps / 10000

    grid = [{"or_min": m, "stop": s, "r": r, "cost": cost}
            for m in (5, 15, 30) for s in ("mid", "low") for r in (1.0, 1.5, 2.0, 3.0)]
    pack_default = {"or_min": 15, "stop": "mid", "r": 2.0, "cost": cost}
    readme_example = {"or_min": 15, "stop": "mid", "r": 1.0, "cost": cost}

    report = {"tickers": sorted(universe), "days": [str(all_days[0]), str(all_days[-1])],
              "cost_bps_per_side": a.cost_bps, "results": []}

    print("\n== pack settings (cost %.1f bps a side) ==" % a.cost_bps)
    for name, cfg in (("pack default: OR15, stop mid, 2R", pack_default),
                      ("README example: OR15, stop mid, 1R", readme_example)):
        tr = run(universe, cfg)
        base = run(universe, cfg, baseline=True)
        zero = run(universe, dict(cfg, cost=0.0))
        print("%-36s %s" % (name, fmt(stats([t["R"] for t in tr]))))
        print("%-36s %s" % ("   same, zero costs", fmt(stats([t["R"] for t in zero]))))
        print("%-36s %s" % ("   baseline (random entry time)", fmt(stats([t["R"] for t in base]))))
        report["results"].append({"name": name, "cfg": cfg, "stats": stats([t["R"] for t in tr]),
                                  "zero_cost": stats([t["R"] for t in zero]),
                                  "baseline": stats([t["R"] for t in base]),
                                  "exits": {k: sum(1 for t in tr if t["why"] == k)
                                            for k in ("stop", "target", "flat", "close")}})

    print("\n== grid: %d variants ==" % len(grid))
    rows = []
    for cfg in grid:
        s = stats([t["R"] for t in run(universe, cfg)])
        rows.append((cfg, s))
        print("OR%-2d %-3s %.1fR  %s" % (cfg["or_min"], cfg["stop"], cfg["r"], fmt(s)))
    report["grid"] = [{"cfg": c, "stats": s} for c, s in rows]

    # walk-forward: pick the best variant on the first half of the days, test it on the second half
    mid = all_days[len(all_days) // 2]
    ins = [(c, stats([t["R"] for t in run(universe, c, lambda d: d < mid)])) for c in grid]
    ins = [x for x in ins if x[1]["n"] >= 20]
    if ins:
        best = max(ins, key=lambda x: x[1]["avg_R"])
        oos = stats([t["R"] for t in run(universe, best[0], lambda d: d >= mid)])
        print("\n== walk-forward (split at %s) ==" % mid)
        print("best in-sample  OR%d %s %.1fR  %s" % (best[0]["or_min"], best[0]["stop"], best[0]["r"], fmt(best[1])))
        print("same, out-of-sample          %s" % fmt(oos))
        report["walk_forward"] = {"split": str(mid), "cfg": best[0], "in_sample": best[1], "out_of_sample": oos}

    if a.out:
        with open(a.out, "w") as f:
            json.dump(report, f, indent=1, default=str)
        print("\nwrote", a.out)


if __name__ == "__main__":
    main()
