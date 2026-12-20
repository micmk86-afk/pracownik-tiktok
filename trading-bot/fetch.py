#!/usr/bin/env python3
"""Download bars from Yahoo's free chart endpoint into <out>/<TICKER>.json.gz (default: 60 days of 5-minute bars)."""
import gzip, os, sys, time, urllib.request

URL = "https://query1.finance.yahoo.com/v8/finance/chart/{}?range={}&interval={}&includePrePost=false"
HERE = os.path.dirname(os.path.abspath(__file__))


def fetch(sym, rng="60d", interval="5m"):
    req = urllib.request.Request(URL.format(sym.replace(".", "-"), rng, interval), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("tickers", nargs="*")
    ap.add_argument("--range", default="60d")
    ap.add_argument("--interval", default="5m")
    ap.add_argument("--list", default=os.path.join(HERE, "tickers.txt"))
    ap.add_argument("--out", default=os.path.join(HERE, "data"))
    a = ap.parse_args()
    tickers = a.tickers or open(a.list).read().split()
    out = a.out
    os.makedirs(out, exist_ok=True)
    ok = bad = 0
    for sym in tickers:
        for attempt in range(3):
            try:
                body = fetch(sym, a.range, a.interval)
                with gzip.open(os.path.join(out, sym + ".json.gz"), "wb") as f:
                    f.write(body)
                ok += 1
                break
            except Exception as e:  # rate limit or a bad ticker: back off, then give up
                err = e
                time.sleep(2 * (attempt + 1))
        else:
            bad += 1
            print("skip", sym, err, file=sys.stderr)
        time.sleep(0.3)
    print("downloaded %d, failed %d" % (ok, bad))


if __name__ == "__main__":
    main()
