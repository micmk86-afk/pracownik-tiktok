#!/usr/bin/env python3
"""Paper-trading signals sent to Telegram (WhatsApp as a fallback). No real orders, ever.

  python3 paper.py orb        intraday: opening-range breakout on the watchlist; run every 5 minutes
                              during the US session. Opens a paper position on a trigger (KUPNO) and
                              closes it on the stop, the target or at 15:55 New York time (SPRZEDAŻ)
  python3 paper.py rotation   after the close: monthly top-3 ETF momentum; says what to hold when it changes
  python3 paper.py summary    the paper ledger so far: trades, win rate, result in R and in dollars

Every message is marked PAPIER. The ledger lives in paper/ledger.json, so the results can be checked
later against the backtest. Without Telegram/WhatsApp settings the messages are only printed.

Both strategies FAILED to show a reliable edge in the backtests (see WYNIKI.md). This is a way to watch
them live without money, not a recommendation.
"""
import datetime as dt
import json
import math
import os
import sys
import urllib.request
from zoneinfo import ZoneInfo

import notify

HERE = os.path.dirname(os.path.abspath(__file__))
LEDGER = os.path.join(HERE, "paper", "ledger.json")
NY = ZoneInfo("America/New_York")
WATCHLIST = ["AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL", "TSLA", "AMD", "NFLX", "AVGO",
             "JPM", "XOM", "COST", "LLY", "UNH", "BA", "DIS", "INTC", "PLTR", "COIN"]
RISK_ETFS = ["SPY", "QQQ", "IWM", "DIA", "MDY", "EFA", "EEM", "VGK", "EWJ", "HYG", "GLD", "SLV",
             "DBC", "USO", "VNQ", "XLK", "XLF", "XLE", "XLV", "XLY", "XLP", "XLI", "XLU", "XLB"]
RISK_USD = 50.0        # paper risk per ORB trade
OR_MIN, TARGET_R = 15, 2.0
ROTATION_USD = 10000.0  # paper money in the rotation


def chart(sym, rng, interval):
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/%s?range=%s&interval=%s&includePrePost=false"
           % (sym.replace(".", "-"), rng, interval))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())["chart"]["result"][0]


def load_ledger():
    if os.path.exists(LEDGER):
        with open(LEDGER) as f:
            return json.load(f)
    return {"orb": {"open": {}, "closed": [], "done": {}}, "rotation": {"holdings": [], "month": None, "history": []}}


def save_ledger(led):
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
    with open(LEDGER, "w") as f:
        json.dump(led, f, indent=1)


def say(text):
    text = "📄 PAPIER (bez prawdziwych pieniędzy)\n" + text
    try:
        print("[%s]\n%s\n" % (notify.send(text), text))
    except RuntimeError as e:
        print("[nie wysłano: %s]\n%s\n" % (str(e).splitlines()[0], text))


# ------------------------------------------------------------------------------ ORB
def today_bars(sym, now):
    r = chart(sym, "1d", "5m")
    q = r["indicators"]["quote"][0]
    bars = []
    for i, ts in enumerate(r.get("timestamp") or []):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        if None in (o, h, l, c):
            continue
        t = dt.datetime.fromtimestamp(ts, NY)
        if t.date() == now.date() and t + dt.timedelta(minutes=5) <= now and t.time() >= dt.time(9, 30):
            bars.append((t, o, h, l, c))
    return bars


def orb(now=None):
    now = now or dt.datetime.now(NY)
    if now.weekday() >= 5 or not dt.time(9, 45) <= now.time() <= dt.time(16, 10):
        print("poza sesją USA (%s czasu NY)" % now.strftime("%a %H:%M"))
        return
    led = load_ledger()
    book = led["orb"]
    today = now.date().isoformat()
    for sym in WATCHLIST:
        try:
            bars = today_bars(sym, now)
        except Exception as e:
            print("skip", sym, e)
            continue
        n_or = OR_MIN // 5
        if len(bars) <= n_or:
            continue
        pos = book["open"].get(sym)
        if pos is None and book["done"].get(sym) != today:
            hi = max(b[2] for b in bars[:n_or])
            lo = min(b[3] for b in bars[:n_or])
            for i in range(n_or, len(bars)):
                end = (bars[i][0] + dt.timedelta(minutes=5)).time()
                if end > dt.time(15, 30):
                    break
                if bars[i][4] > hi:
                    entry = bars[i][4]
                    stop = math.floor((hi + lo) / 2 * 100) / 100
                    risk = entry - stop
                    if risk <= 0.01:
                        break
                    shares = int(RISK_USD // risk)
                    pos = {"symbol": sym, "date": today, "time": end.strftime("%H:%M"), "entry": entry,
                           "stop": stop, "target": round(entry + TARGET_R * risk, 2), "shares": shares,
                           "bar": i}
                    book["open"][sym] = pos
                    book["done"][sym] = today
                    say(notify.signal_text("KUPNO", sym, entry, stop, pos["target"],
                                           "%d akcji, ryzyko ok. %.0f USD. Wybicie zakresu otwarcia o %s NY." % (
                                               shares, shares * risk, pos["time"])))
                    break
        pos = book["open"].get(sym)
        if pos is None or pos["date"] != today:
            continue
        exit_px = why = None
        for t, o, h, l, c in bars[pos["bar"] + 1:]:
            if t.time() >= dt.time(15, 55):
                exit_px, why = o, "zamknięcie przed końcem sesji"
            elif o <= pos["stop"] or l <= pos["stop"]:
                exit_px, why = min(o, pos["stop"]), "stop-loss"
            elif o >= pos["target"] or h >= pos["target"]:
                exit_px, why = max(o, pos["target"]), "cel osiągnięty"
            if exit_px is not None:
                break
        if exit_px is None and now.time() >= dt.time(16, 0) and bars:
            exit_px, why = bars[-1][4], "koniec sesji"
        if exit_px is not None:
            r_mult = (exit_px - pos["entry"]) / (pos["entry"] - pos["stop"])
            usd = (exit_px - pos["entry"]) * pos["shares"]
            pos.update({"exit": exit_px, "why": why, "R": r_mult, "usd": usd})
            book["closed"].append(pos)
            del book["open"][sym]
            say(notify.signal_text("SPRZEDAŻ", sym, exit_px, note="%s: %+.2fR, %+.2f USD na %d akcjach." % (
                why, r_mult, usd, pos["shares"])))
    # positions left from an earlier day (missed runs): close them at their last known state
    for sym, pos in list(book["open"].items()):
        if pos["date"] != today:
            pos.update({"exit": None, "why": "brak danych z końca sesji", "R": 0.0, "usd": 0.0})
            book["closed"].append(pos)
            del book["open"][sym]
    save_ledger(led)


# ------------------------------------------------------------------------------ rotation
def rotation(force=False):
    led = load_ledger()
    rot = led["rotation"]
    closes = {}
    for sym in RISK_ETFS + ["IEF"]:
        try:
            r = chart(sym, "2y", "1d")
            adj = r["indicators"]["adjclose"][0]["adjclose"]
            closes[sym] = [x for x in adj if x]
        except Exception as e:
            print("skip", sym, e)
    month = dt.datetime.now(NY).strftime("%Y-%m")
    if rot["month"] == month and not force:
        print("rotacja na %s już ustalona: %s" % (month, ", ".join(rot["holdings"])))
        return
    mom = {s: c[-22] / c[-253] - 1 for s, c in closes.items() if s != "IEF" and len(c) > 253}
    ranked = sorted(mom, key=mom.get, reverse=True)
    new = [s for s in ranked[:3] if mom[s] > 0] or ["IEF"]
    old = rot["holdings"]
    if rot["holdings"]:  # mark the previous month to market
        prev = rot["history"][-1]
        ret = sum(closes[s][-1] / prev["prices"][s] - 1 for s in old if s in closes) / len(old)
        prev["return"] = ret
    rot["history"].append({"month": month, "holdings": new, "prices": {s: closes[s][-1] for s in new}})
    rot["holdings"], rot["month"] = new, month
    save_ledger(led)
    sells = [s for s in old if s not in new]
    buys = [s for s in new if s not in old]
    lines = ["ROTACJA ETF, %s" % month,
             "Trzymaj: %s (po %.0f USD papierowo)" % (", ".join(new), ROTATION_USD / len(new))]
    if sells:
        lines.append("SPRZEDAŻ: " + ", ".join(sells))
    if buys:
        lines.append("KUPNO: " + ", ".join("%s @ %.2f" % (s, closes[s][-1]) for s in buys))
    lines.append("Momentum 12 mies.: " + ", ".join("%s %+.0f%%" % (s, 100 * mom[s]) for s in ranked[:5]))
    lines.append("Reguła: 3 ETF-y z najlepszym momentum, przegląd raz w miesiącu. Nie porada inwestycyjna.")
    say("\n".join(lines))


# ------------------------------------------------------------------------------ summary
def summary():
    led = load_ledger()
    cl = [t for t in led["orb"]["closed"] if t.get("exit") is not None]
    lines = ["PODSUMOWANIE"]
    if cl:
        wins = sum(t["R"] > 0 for t in cl)
        lines.append("ORB: %d transakcji, trafione %d (%.0f%%), razem %+.1fR, %+.0f USD" % (
            len(cl), wins, 100 * wins / len(cl), sum(t["R"] for t in cl), sum(t["usd"] for t in cl)))
        lines.append("(backtest: średnio -0,06R na transakcję)")
    else:
        lines.append("ORB: brak zamkniętych transakcji")
    hist = [h for h in led["rotation"]["history"] if "return" in h]
    if hist:
        eq = 1.0
        for h in hist:
            eq *= 1 + h["return"]
        lines.append("Rotacja: %d miesięcy, wynik %+.1f%%" % (len(hist), 100 * (eq - 1)))
    lines.append("Otwarte ORB: " + (", ".join(led["orb"]["open"]) or "brak"))
    say("\n".join(lines))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "orb":
        orb()
    elif cmd == "rotation":
        rotation(force="--force" in sys.argv)
    elif cmd == "summary":
        summary()
    else:
        print(__doc__)
        sys.exit(2)
