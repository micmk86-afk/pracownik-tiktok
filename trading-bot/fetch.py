#!/usr/bin/env python3
"""Download 60 days of 5-minute bars from Yahoo's free chart endpoint into data/<TICKER>.json.gz."""
import gzip, os, sys, time, urllib.request

URL = "https://query1.finance.yahoo.com/v8/finance/chart/{}?range=60d&interval=5m&includePrePost=false"
HERE = os.path.dirname(os.path.abspath(__file__))


def fetch(sym):
    req = urllib.request.Request(URL.format(sym.replace(".", "-")), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def main():
    tickers = sys.argv[1:] or open(os.path.join(HERE, "tickers.txt")).read().split()
    out = os.path.join(HERE, "data")
    os.makedirs(out, exist_ok=True)
    ok = bad = 0
    for sym in tickers:
        for attempt in range(3):
            try:
                body = fetch(sym)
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
