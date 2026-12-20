#!/usr/bin/env python3
"""Test longer-horizon strategies on 10 years of daily bars (Yahoo, adjusted for splits and dividends).

Strategies
  trend    each ETF: hold it while the close is above its 200-day average, else cash (SHY)
  rotation monthly: hold the 3 ETFs with the best 12-month momentum (skipping the last month)
           when that momentum is positive, else IEF
  rsi2     Connors: buy when 2-day RSI < 10 and close > 200-day average, sell when close > 5-day average
           (or after 10 days). Trade by trade, ETFs and stocks
  dip      buy after a 3-day fall of 5% or more while above the 200-day average, sell after 5 days

Honesty rules
  * a signal at today's close earns from tomorrow on: no look-ahead
  * costs on every trade (default 10 bps a side; --fx-bps adds currency conversion, e.g. 50 for XTB in PLN)
  * every trade strategy is compared with random entries of the same length in the same stocks
    (stocks went up a lot in 10 years, so a positive average alone proves nothing)
  * in-sample up to 2021-12-31, out-of-sample from 2022: a rule must hold up in both
  * the stock list is today's large caps, so stock results are flattered (survivorship bias); ETFs are not
"""
import argparse
import datetime as dt
import gzip
import json
import math
import os
import random
import statistics

HERE = os.path.dirname(os.path.abspath(__file__))
SPLIT = dt.date(2022, 1, 1)
ETFS = [l.strip() for l in open(os.path.join(HERE, "etfs.txt")) if l.strip()]
RISK_ETFS = [e for e in ETFS if e not in ("SHY", "IEF", "TLT", "LQD")]


def load(path):
    with gzip.open(path, "rt") as f:
        r = json.load(f)["chart"]["result"][0]
    ts = r.get("timestamp") or []
    adj = r["indicators"].get("adjclose", [{}])[0].get("adjclose") or r["indicators"]["quote"][0]["close"]
    out = []
    for t, c in zip(ts, adj):
        if c:
            out.append((dt.datetime.utcfromtimestamp(t).date(), c))
    return out


def sma(xs, n, i):
    return sum(xs[i - n + 1:i + 1]) / n


def rsi(xs, n, i):
    gains = losses = 0.0
    for k in range(i - n + 1, i + 1):
        d = xs[k] - xs[k - 1]
        gains += max(d, 0)
        losses += max(-d, 0)
    if losses == 0:
        return 100.0
    return 100 - 100 / (1 + gains / losses)


def curve_stats(rets, dates):
    """Daily returns -> CAGR, vol, Sharpe, max drawdown."""
    if not rets:
        return {}
    eq, peak, dd = 1.0, 1.0, 0.0
    for r in rets:
        eq *= 1 + r
        peak = max(peak, eq)
        dd = max(dd, 1 - eq / peak)
    years = (dates[-1] - dates[0]).days / 365.25 or 1
    mu, sd = statistics.fmean(rets), statistics.pstdev(rets)
    return {"cagr": eq ** (1 / years) - 1, "vol": sd * math.sqrt(252),
            "sharpe": mu / sd * math.sqrt(252) if sd else 0, "max_dd": dd, "years": years}


def trade_stats(rs, base, seed=19):
    n = len(rs)
    if n < 2:
        return {"n": n}
    rnd = random.Random(seed)
    edge = [r - b for r, b in zip(rs, base)]
    boots = sorted(statistics.fmean(rnd.choices(edge, k=n)) for _ in range(3000))
    sd = statistics.pstdev(edge)
    return {"n": n, "win": sum(r > 0 for r in rs) / n, "avg": statistics.fmean(rs),
            "baseline_avg": statistics.fmean(base), "edge": statistics.fmean(edge),
            "edge_ci95": (boots[75], boots[2925]), "t": statistics.fmean(edge) / (sd / math.sqrt(n)) if sd else 0}


def aligned(data, syms):
    common = None
    for s in syms:
        ds = {d for d, _ in data[s]}
        common = ds if common is None else common & ds
    days = sorted(common)
    px = {s: dict(data[s]) for s in syms}
    return days, {s: [px[s][d] for d in days] for s in syms}


# ---------------------------------------------------------------- portfolio strategies
def trend(data, cost):
    syms = [s for s in RISK_ETFS if s in data] + ["SHY"]
    days, px = aligned(data, syms)
    out = {}
    for s in syms[:-1]:
        c, cash = px[s], px["SHY"]
        strat, bh, pos = [], [], 0
        for i in range(200, len(days) - 1):
            r_risk = c[i + 1] / c[i] - 1
            r_cash = cash[i + 1] / cash[i] - 1
            new = 1 if c[i] > sma(c, 200, i) else 0
            r = (r_risk if new else r_cash) - (2 * cost if new != pos else 0)
            pos = new
            strat.append((days[i + 1], r))
            bh.append((days[i + 1], r_risk))
        out[s] = {"strategy": strat, "buy_hold": bh}
    return out


def rotation(data, cost, top=3):
    syms = [s for s in RISK_ETFS if s in data] + ["IEF"]
    days, px = aligned(data, syms)
    held, rets, month = [], [], None
    for i in range(253, len(days) - 1):
        if days[i].month != month:  # rebalance on the first trading day of a month
            month = days[i].month
            mom = {s: px[s][i - 21] / px[s][i - 252] - 1 for s in syms[:-1]}
            best = [s for s in sorted(mom, key=mom.get, reverse=True)[:top] if mom[s] > 0]
            new = best or ["IEF"]
            turnover = len(set(new) ^ set(held)) / max(len(new), 1)
            held, pay = new, turnover * cost
        else:
            pay = 0
        r = statistics.fmean(px[s][i + 1] / px[s][i] - 1 for s in held) - pay
        rets.append((days[i + 1], r))
    spy = [(days[i + 1], px["SPY"][i + 1] / px["SPY"][i] - 1) for i in range(253, len(days) - 1)]
    ew = [(days[i + 1], statistics.fmean(px[s][i + 1] / px[s][i] - 1 for s in syms[:-1]))
          for i in range(253, len(days) - 1)]
    return {"strategy": rets, "SPY": spy, "equal_weight_ETFs": ew}


# ---------------------------------------------------------------- trade strategies
def trades(data, syms, rule, cost, seed=19):
    """rule(c, i) -> exit index or None. Returns [(date, sym, ret, baseline_ret)]."""
    rnd = random.Random(seed)
    out = []
    for s in syms:
        if s not in data or len(data[s]) < 260:
            continue
        ds = [d for d, _ in data[s]]
        c = [x for _, x in data[s]]
        i = 200
        while i < len(c) - 1:
            ex = rule(c, i)
            if ex is None:
                i += 1
                continue
            ret = c[ex] / c[i] * (1 - cost) / (1 + cost) - 1
            hold = ex - i
            j = rnd.randrange(200, len(c) - hold)  # random entry, same stock, same length
            base = c[j + hold] / c[j] * (1 - cost) / (1 + cost) - 1
            out.append((ds[i], s, ret, base))
            i = ex + 1
    return out


def rsi2_rule(c, i):
    if i + 1 >= len(c) or rsi(c, 2, i) >= 10 or c[i] <= sma(c, 200, i):
        return None
    for k in range(i + 1, min(i + 11, len(c))):
        if c[k] > sma(c, 5, k):
            return k
    return min(i + 10, len(c) - 1)


def dip_rule(c, i):
    if i + 5 >= len(c) or c[i] / c[i - 3] - 1 > -0.05 or c[i] <= sma(c, 200, i):
        return None
    return i + 5


def split_stats(tr):
    ins = [t for t in tr if t[0] < SPLIT]
    oos = [t for t in tr if t[0] >= SPLIT]
    return {"all": trade_stats([t[2] for t in tr], [t[3] for t in tr]),
            "in_sample": trade_stats([t[2] for t in ins], [t[3] for t in ins]),
            "out_of_sample": trade_stats([t[2] for t in oos], [t[3] for t in oos])}


def split_curve(series):
    ds = [d for d, _ in series]
    rs = [r for _, r in series]
    ins = [(d, r) for d, r in series if d < SPLIT]
    oos = [(d, r) for d, r in series if d >= SPLIT]
    return {"all": curve_stats(rs, ds),
            "in_sample": curve_stats([r for _, r in ins], [d for d, _ in ins]),
            "out_of_sample": curve_stats([r for _, r in oos], [d for d, _ in oos])}


def pct(x):
    return "%+6.1f%%" % (100 * x)


def show_curve(name, s):
    out = []
    for k in ("all", "in_sample", "out_of_sample"):
        v = s[k]
        out.append("%s CAGR %s DD %s Sh %.2f" % (k[:3], pct(v["cagr"]), pct(-v["max_dd"]), v["sharpe"]))
    print("%-24s %s" % (name, " | ".join(out)))


def show_trades(name, s):
    out = []
    for k in ("all", "in_sample", "out_of_sample"):
        v = s[k]
        if v["n"] < 2:
            out.append("%s n=%d" % (k[:3], v["n"]))
            continue
        lo, hi = v["edge_ci95"]
        out.append("%s n=%5d win %4.1f%% avg %s edge %s [%s,%s] t=%+.1f" % (
            k[:3], v["n"], 100 * v["win"], pct(v["avg"]), pct(v["edge"]), pct(lo), pct(hi), v["t"]))
    print("%-14s %s" % (name, "\n               ".join(out)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(HERE, "data-daily"))
    ap.add_argument("--cost-bps", type=float, default=10)
    ap.add_argument("--fx-bps", type=float, default=0, help="currency conversion per side, e.g. 50 for XTB in PLN")
    ap.add_argument("--out")
    a = ap.parse_args()
    cost = (a.cost_bps + a.fx_bps) / 10000
    data = {f.split(".")[0]: load(os.path.join(a.data, f)) for f in sorted(os.listdir(a.data))}
    stocks = [s for s in data if s not in ETFS]
    print("symbols %d (ETFs %d, stocks %d), cost %.0f bps a side%s, split %s" % (
        len(data), len(data) - len(stocks), len(stocks), a.cost_bps + a.fx_bps,
        " (incl. FX %.0f)" % a.fx_bps if a.fx_bps else "", SPLIT))
    report = {"cost_bps": a.cost_bps, "fx_bps": a.fx_bps}

    print("\n== trend: 200-day average timing vs buy & hold ==")
    t = trend(data, cost)
    report["trend"] = {}
    better = 0
    for s, v in t.items():
        st, bh = split_curve(v["strategy"]), split_curve(v["buy_hold"])
        report["trend"][s] = {"strategy": st, "buy_hold": bh}
        better += st["out_of_sample"]["sharpe"] > bh["out_of_sample"]["sharpe"]
        if s in ("SPY", "QQQ", "IWM", "EFA", "EEM", "GLD"):
            show_curve(s + " trend", st)
            show_curve(s + " buy&hold", bh)
    print("trend beat buy&hold on risk-adjusted return (out-of-sample Sharpe) in %d of %d ETFs" % (better, len(t)))

    print("\n== rotation: top-3 ETF momentum, monthly ==")
    r = rotation(data, cost)
    report["rotation"] = {k: split_curve(v) for k, v in r.items()}
    for k, v in report["rotation"].items():
        show_curve(k, v)

    print("\n== trade strategies: edge = trade return minus random entry of the same length ==")
    report["trades"] = {}
    for name, rule in (("rsi2", rsi2_rule), ("dip", dip_rule)):
        for uni, syms in (("ETFs", RISK_ETFS), ("stocks", stocks)):
            tr = trades(data, syms, rule, cost)
            s = split_stats(tr)
            report["trades"]["%s %s" % (name, uni)] = s
            show_trades("%s %s" % (name, uni), s)

    if a.out:
        with open(a.out, "w") as f:
            json.dump(report, f, indent=1, default=str)
        print("\nwrote", a.out)


if __name__ == "__main__":
    main()
