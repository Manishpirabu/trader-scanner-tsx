#!/usr/bin/env python3
"""TSX Chart Scanner (skill: trader-scanner-tsx). Standard library only.

Copyright (c) 2026 Manishpirabu. MIT License, see LICENSE. Provided "AS IS",
without warranty. Educational use only, NOT financial advice: see DISCLAIMER.md.

PURPOSE
    Scan the Toronto Stock Exchange (TSX) for chart setups on DAILY closes,
    using the same five rules as the US `trader-scanner` skill:

        breakout_20d     the last close is above every close of the 20 before it
        bull_flag        up more than 10 % over the 10 sessions before the last 5,
                         then the last 5 closes inside a 5 % range
        reclaim_ma20     closed under the 20-day average, then closed above it
        oversold         RSI 14 (Wilder) under 30
        oversold_bounce  RSI 14 was under 30 the session before and the last close is up

    A scan is a list of charts that match a rule, NOT a list of stocks to buy.

USAGE
    python scan_tsx.py universe                     # TSX directory -> trader/universe-tsx.txt
    python scan_tsx.py universe --include etf,cdr   # also keep ETFs/funds and CDRs
    python scan_tsx.py daily                        # scan the universe -> trader/watchlist-tsx.json
    python scan_tsx.py daily --symbols RY,TD,SHOP,BBD.B
    python scan_tsx.py daily --limit 200 --min-price 2 --min-volume 100000

DATA SOURCES (both free, both unofficial / undocumented, both can change)
    * Symbol list: the TSX company directory JSON that tsx.com's own search page
      uses: https://www.tsx.com/json/company-directory/search/tsx/^<letter>
      One request per starting character (A-Z, 0-9).
    * Prices: Yahoo Finance "spark" endpoint, 20 symbols per request, 3 months
      of daily bars. A TSX ticker is written for Yahoo as BBD.B -> BBD-B.TO.

WHY A SEPARATE SCRIPT (and not a flag on the US scan.py)?
    The US scanner is tied to US-only pieces (Nasdaq Trader symbol files, the
    NYSE holiday calendar, US share filters). Keeping TSX logic in its own small,
    fully commented file avoids editing third-party code and keeps the US skill
    untouched when it gets updated.

OUTPUT / EXIT CODE
    Exit 0 when the scan found at least one match, 1 when it found nothing or
    could not run (the reason is printed as one plain line on stderr).
"""

import argparse
import datetime
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

# ---------------------------------------------------------------- constants

# A browser-like User-Agent: both tsx.com and Yahoo reject some default
# Python user agents. No personal data is sent with any request.
UA = "Mozilla/5.0 (compatible; trader-scanner-tsx/1.0)"

TSX_DIRECTORY_URL = "https://www.tsx.com/json/company-directory/search/tsx/"
# The directory search is by first character, so we walk A-Z and 0-9.
DIRECTORY_KEYS = [chr(c) for c in range(ord("A"), ord("Z") + 1)] + [str(d) for d in range(10)]

# query2 first; query1 is the fallback on rate limits (429) or server errors.
YAHOO_HOSTS = ("https://query2.finance.yahoo.com", "https://query1.finance.yahoo.com")
SPARK_MAX = 20        # Yahoo's spark endpoint refuses more than 20 symbols per request
PAUSE = 0.3           # seconds between requests: be polite to free endpoints
BACKOFF = 5.0         # seconds to wait before one retry after a 429
MIN_DAILY_BARS = 30   # need at least 30 complete daily closes for the rules below

DEFAULT_UNIVERSE = "trader/universe-tsx.txt"
DEFAULT_OUT = "trader/watchlist-tsx.json"
NOTE = "A scan is a list of charts that match a rule, not a list of stocks to buy."

# Setup keys and their human labels, in the order they are reported.
SETUPS = [
    ("breakout_20d", "20-day closing-high breakout"),
    ("bull_flag", "bull flag"),
    ("reclaim_ma20", "reclaimed the 20-day average"),
    ("oversold", "oversold (RSI under 30)"),
    ("oversold_bounce", "oversold bounce"),
]
LABEL = dict(SETUPS)

# TSX session close (16:00 Toronto time = US Eastern time). Used only to decide
# whether TODAY's daily bar is complete. Holidays need no table: on a holiday
# Yahoo simply has no bar for that day.
SESSION_CLOSE = datetime.time(16, 0)


class ScanError(Exception):
    """A plain, user-facing failure (network down, bad file, no symbols...)."""


# ---------------------------------------------------------------- time helpers

def _nth_sunday(year, month, n):
    """Date of the n-th Sunday of a month (used for the DST switch dates)."""
    d = datetime.date(year, month, 1)
    d += datetime.timedelta(days=(6 - d.weekday()) % 7)  # first Sunday
    return d + datetime.timedelta(weeks=n - 1)


def toronto_offset(utc):
    """UTC offset of Toronto (= New York) for a naive UTC datetime.

    Canada and the US share the same DST rule: summer time runs from the
    2nd Sunday of March, 2:00 local (07:00 UTC) to the 1st Sunday of November,
    2:00 local (06:00 UTC). We compute it ourselves so the script needs no
    time-zone database (Windows Python often has none).
    """
    start = datetime.datetime.combine(_nth_sunday(utc.year, 3, 2), datetime.time(7))
    end = datetime.datetime.combine(_nth_sunday(utc.year, 11, 1), datetime.time(6))
    return datetime.timedelta(hours=-4 if start <= utc < end else -5)


def to_toronto(utc):
    """Naive UTC datetime -> naive Toronto local datetime."""
    return utc + toronto_offset(utc)


def ts_to_toronto(ts):
    """Unix timestamp (seconds) -> naive Toronto local datetime."""
    return to_toronto(datetime.datetime.utcfromtimestamp(ts))


def utc_now():
    """Current time as a naive UTC datetime (kept in one place for testing)."""
    return datetime.datetime.utcnow()


# ---------------------------------------------------------------- network

def http_get(url, timeout=20):
    """Plain GET that returns the body as text. Raises urllib errors."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def yahoo_get(path):
    """GET a Yahoo Finance path with a small, polite retry policy.

    Order: query2, then query1 if query2 answers 429 (rate limit) or 5xx.
    If a 429 was seen, wait BACKOFF seconds and try both hosts once more.
    Any other 4xx is final. Returns the response text or raises ScanError.
    """
    last = "no answer"
    for attempt in (0, 1):
        saw_429 = False
        for host in YAHOO_HOSTS:
            try:
                return http_get(host + path)
            except urllib.error.HTTPError as e:
                last = "HTTP %d" % e.code
                e.close()
                if e.code == 429:
                    saw_429 = True
                    continue
                if e.code >= 500:
                    continue
                raise ScanError("Yahoo answered %s" % last)
            except (urllib.error.URLError, OSError) as e:
                last = str(getattr(e, "reason", e))
                continue
        if attempt == 0 and saw_429:
            time.sleep(BACKOFF)
            continue
        break
    raise ScanError("Yahoo answered %s" % last)


# ---------------------------------------------------------------- symbols

def to_yahoo(sym):
    """TSX ticker -> Yahoo ticker.  RY -> RY.TO,  BBD.B -> BBD-B.TO,  AP.UN -> AP-UN.TO."""
    return sym.upper().replace(".", "-") + ".TO"


def classify(symbol, company, instrument):
    """Decide what kind of listing a TSX instrument is.

    Inputs:  the TSX symbol (e.g. "BCE.PR.A"), the company name and the
             instrument (share class) name from the directory.
    Output:  one of "stock", "etf", "cdr", or None (always excluded).

    Why these rules: the directory mixes common shares with preferreds,
    debentures, warrants, US-dollar lines, ETFs and Canadian Depositary
    Receipts (CDRs, i.e. US companies traded in CAD). A chart scan of
    "stocks" should only see ordinary equity, so the rest is filtered out
    by the symbol suffix first (most reliable), then by the names.
    """
    parts = symbol.upper().split(".")
    suffix = parts[1:]  # e.g. ["PR", "A"], ["UN"], ["B"], []
    # 1. Suffixes that are never ordinary equity:
    #    PR / PF = preferred shares, DB = debentures, WT = warrants,
    #    R / RT = rights, U = a US-dollar trading line of the same security.
    if suffix and suffix[0] in ("PR", "PF", "DB", "WT", "R", "RT", "U"):
        return None
    # 2. Anything with more than one suffix part is a special security.
    if len(suffix) > 1:
        return None
    # 3. Allowed suffixes: none, a single class letter (A, B, C...) or UN (trust/REIT units).
    if suffix and not (suffix[0] == "UN" or re.fullmatch(r"[A-Z]", suffix[0])):
        return None
    names = (company + " " + instrument).upper()
    # 4. CDRs (US companies listed in Canada) are tagged by name.
    if "CDR" in names:
        return "cdr"
    # 5. Trust / REIT units (.UN) are kept as equity unless the name says ETF.
    #    Why: Canadian income trusts such as "Boston Pizza Royalties Income Fund"
    #    (BPF.UN) or "Chemtrade Logistics Income Fund" (CHE.UN) are operating
    #    businesses even though their names say "Fund". Trade-off: a few
    #    closed-end funds that trade as .UN units also land here.
    if suffix == ["UN"] and not re.search(r"\bETFS?\b", names):
        return "stock"
    # 6. ETFs and other funds. Lettered ETF series (.F hedged, .T, .L, .V ...)
    #    also land here because their names say ETF / Fund.
    if re.search(r"\bETFS?\b|\bFUNDS?\b|\bPORTFOLIO\b|\bINDEX\b", names):
        return "etf"
    return "stock"


def fetch_directory(pause):
    """Download the whole TSX directory. Returns [(symbol, name, kind_or_None)].

    One request per starting character. A failed letter is reported and
    skipped so one bad answer does not lose the whole universe.
    """
    rows, failed = {}, []
    for k, key in enumerate(DIRECTORY_KEYS):
        if k and pause:
            time.sleep(pause)
        url = TSX_DIRECTORY_URL + urllib.parse.quote("^" + key)
        try:
            doc = json.loads(http_get(url))
        except (urllib.error.URLError, OSError, ValueError) as e:
            failed.append("%s (%s)" % (key, getattr(e, "reason", e)))
            continue
        for company in doc.get("results") or []:
            cname = company.get("name") or ""
            # One company can have several instruments (classes, units, preferreds...).
            for inst in company.get("instruments") or []:
                sym = (inst.get("symbol") or "").strip().upper()
                if sym:
                    rows[sym] = (sym, cname, classify(sym, cname, inst.get("name") or ""))
    if not rows:
        raise ScanError("the TSX directory returned nothing (failed: %s)" % (", ".join(failed) or "all"))
    return sorted(rows.values()), failed


# ---------------------------------------------------------------- price data

def parse_spark(text, wanted):
    """Yahoo spark JSON -> {OUR_SYMBOL: {"t": [...], "c": [...], "meta": {...}}}.

    `wanted` maps Yahoo symbols back to ours (BBD-B.TO -> BBD.B). Symbols
    Yahoo does not know are simply missing from the result.
    """
    doc = json.loads(text)
    out = {}
    for item in ((doc or {}).get("spark") or {}).get("result") or []:
        resp = item.get("response") or []
        if not resp:
            continue
        res = resp[0]
        ysym = (item.get("symbol") or "").upper()
        quote = ((res.get("indicators") or {}).get("quote") or [{}])[0] or {}
        out[wanted.get(ysym, ysym)] = {
            "t": res.get("timestamp") or [],
            "c": quote.get("close") or [],
            "meta": res.get("meta") or {},
        }
    return out


def fetch_spark(symbols, pause, quiet):
    """Fetch 3 months of daily bars in batches of 20. Returns (data, failed)."""
    data, failed = {}, {}
    batches = [symbols[i:i + SPARK_MAX] for i in range(0, len(symbols), SPARK_MAX)]
    for k, batch in enumerate(batches):
        if k and pause:
            time.sleep(pause)
        wanted = {to_yahoo(s): s for s in batch}
        path = "/v7/finance/spark?symbols=%s&range=3mo&interval=1d" % ",".join(wanted)
        try:
            got = parse_spark(yahoo_get(path), wanted)
        except (ScanError, ValueError) as e:
            for s in batch:
                failed[s] = str(e)
            continue
        for s in batch:
            if s in got:
                data[s] = got[s]
            else:
                failed[s] = "no data from Yahoo"
        if not quiet and len(batches) > 25 and (k + 1) % 25 == 0:
            print("  %d of %d requests" % (k + 1, len(batches)), file=sys.stderr)
    return data, failed


def daily_closes(series, now_utc):
    """[(date, close)] of COMPLETE daily bars, oldest first.

    Null closes are dropped. Today's bar is dropped until 16:00 Toronto time,
    because during the session it is only the price "so far".
    """
    now = to_toronto(now_utc)
    out = {}
    for ts, c in zip(series["t"], series["c"]):
        if c is None:
            continue
        d = ts_to_toronto(ts).date()
        if d > now.date() or (d == now.date() and now.time() < SESSION_CLOSE):
            continue
        out[d] = float(c)  # one bar per day; a later duplicate (live tick) wins
    return sorted(out.items())


# ---------------------------------------------------------------- the rules

def rsi(closes, n=14):
    """Wilder's RSI over `closes` (oldest first). None if there are too few."""
    if len(closes) < n + 1:
        return None
    gains = [max(0.0, closes[i] - closes[i - 1]) for i in range(1, len(closes))]
    losses = [max(0.0, closes[i - 1] - closes[i]) for i in range(1, len(closes))]
    avg_g, avg_l = sum(gains[:n]) / n, sum(losses[:n]) / n
    # Wilder smoothing: each new value weighs 1/n, the running average (n-1)/n.
    for i in range(n, len(gains)):
        avg_g = (avg_g * (n - 1) + gains[i]) / n
        avg_l = (avg_l * (n - 1) + losses[i]) / n
    return 100 - 100 / (1 + avg_g / avg_l) if avg_l else 100.0


def find_setups(c):
    """Daily closes (oldest first, at least MIN_DAILY_BARS) -> (setup keys, RSI).

    Same arithmetic as the US trader-scanner so results are comparable.
    """
    last = c[-1]
    hi20 = max(c[-21:-1])                 # highest close of the 20 sessions before today
    ma20 = sum(c[-20:]) / 20.0            # 20-day average including today
    ma20_prev = sum(c[-21:-1]) / 20.0     # 20-day average as of the session before
    run = c[-6] / c[-16] - 1              # move over the 10 sessions before the last 5
    rng5 = (max(c[-5:]) - min(c[-5:])) / last  # width of the last 5 closes
    r, r_prev = rsi(c), rsi(c[:-1])
    tags = []
    if last > hi20:
        tags.append("breakout_20d")
    if run > 0.10 and rng5 < 0.05:
        tags.append("bull_flag")
    if c[-2] < ma20_prev and last > ma20:
        tags.append("reclaim_ma20")
    if r is not None and r < 30:
        tags.append("oversold")
    if r_prev is not None and r_prev < 30 and last > c[-2]:
        tags.append("oversold_bounce")
    return tags, r


def scan_daily(data, symbols, now_utc, min_price, min_volume):
    """Pure function: apply liquidity filters and the rules to fetched data.

    Returns (hits, counts, last_close_date). Hits are sorted most dollars
    traded first (price x volume), so the most liquid names lead.
    """
    hits, dates = [], {}
    counts = {"requested": len(symbols), "fetched": 0, "illiquid": 0, "short": 0, "scanned": 0}
    for sym in symbols:
        s = data.get(sym)
        if not s:
            continue
        counts["fetched"] += 1
        bars = daily_closes(s, now_utc)
        meta = s["meta"]
        price = meta.get("regularMarketPrice") or (bars[-1][1] if bars else None)
        vol = meta.get("regularMarketVolume")
        if price is None or price < min_price or (min_volume > 0 and (vol is None or vol < min_volume)):
            counts["illiquid"] += 1
            continue
        if len(bars) < MIN_DAILY_BARS:
            counts["short"] += 1
            continue
        counts["scanned"] += 1
        d_last = bars[-1][0]
        dates[d_last] = dates.get(d_last, 0) + 1
        closes = [c for _, c in bars]
        tags, r = find_setups(closes)
        if tags:
            hits.append({"symbol": sym, "yahoo": to_yahoo(sym), "setups": tags,
                         "price_cad": round(closes[-1], 2), "close_date": d_last.isoformat(),
                         "rsi": round(r, 1) if r is not None else None,
                         "volume": int(vol) if vol is not None else None})
    hits.sort(key=lambda h: (-(h["price_cad"] * (h["volume"] or 0)), h["symbol"]))
    # The "as of" date is the most common last-close date (a few stale charts don't move it).
    last_date = max(dates, key=lambda d: (dates[d], d)) if dates else None
    counts["hits"] = len(hits)
    return hits, counts, last_date


# ---------------------------------------------------------------- files

def write_text_or_json(path, text):
    """Write a file, creating its folder first. Only ever under the given path."""
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def read_symbols(a):
    """Symbols to scan: --symbols, else --watchlist file, else the universe file."""
    if a.symbols:
        syms = [s for s in re.split(r"[,\s]+", a.symbols.upper()) if s]
    else:
        path = a.watchlist or a.universe
        if not os.path.exists(path):
            raise ScanError("no %s yet: run `scan_tsx.py universe` first, or pass --symbols" % path)
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        if text.lstrip().startswith("{"):
            # a watchlist JSON written by this tool: take hits[].symbol
            syms = [h["symbol"] for h in json.loads(text).get("hits", [])]
        else:
            # universe text: one "SYMBOL|Name|kind" per line, # = comment
            syms = [ln.split("|")[0].strip().upper() for ln in text.splitlines()
                    if ln.strip() and not ln.startswith("#")]
    syms = [s[:-3] if s.endswith(".TO") else s for s in syms]  # accept RY.TO as RY
    syms = list(dict.fromkeys(syms))                             # de-duplicate, keep order
    if a.limit:
        syms = syms[:a.limit]
    if not syms:
        raise ScanError("no symbols to scan")
    return syms


# ---------------------------------------------------------------- commands

def cmd_universe(a):
    """Build trader/universe-tsx.txt from the TSX directory."""
    include = {"stock"} | {k.strip() for k in (a.include or "").split(",") if k.strip()}
    bad = include - {"stock", "etf", "cdr"}
    if bad:
        raise ScanError("--include takes etf and/or cdr, not %s" % ", ".join(sorted(bad)))
    rows, failed = fetch_directory(a.pause)
    kept = [r for r in rows if r[2] in include]
    by_kind = {}
    for r in rows:
        by_kind[r[2] or "excluded"] = by_kind.get(r[2] or "excluded", 0) + 1
    lines = ["# TSX universe from tsx.com company directory, %s UTC; kinds: %s"
             % (utc_now().strftime("%Y-%m-%d %H:%M"), ",".join(sorted(include)))]
    lines += ["%s|%s|%s" % r for r in kept]
    if not a.no_write:
        write_text_or_json(a.out, "\n".join(lines) + "\n")
    print("TSX directory: %d listings (%s)." % (len(rows), ", ".join(
        "%d %s" % (n, k) for k, n in sorted(by_kind.items()))))
    if failed:
        print("PARTIAL: %d directory requests failed: %s" % (len(failed), ", ".join(failed)))
    print("Kept %d (%s)%s." % (len(kept), ", ".join(sorted(include)),
                               "" if a.no_write else ", wrote " + a.out))
    return 0 if kept else 1


def cmd_daily(a):
    """Fetch daily closes and report which charts match a setup."""
    t0 = time.time()
    now = utc_now()
    symbols = read_symbols(a)
    if not a.quiet and not a.json:
        print("Fetching daily closes for %d TSX symbols (%d Yahoo requests)..."
              % (len(symbols), (len(symbols) + SPARK_MAX - 1) // SPARK_MAX), file=sys.stderr)
    data, failed = fetch_spark(symbols, a.pause, a.quiet or a.json)
    hits, counts, last_date = scan_daily(data, symbols, now, a.min_price, a.min_volume)
    nfailed = len(symbols) - counts["fetched"]
    doc = {"created_by": "trader-scanner-tsx", "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
           "mode": "daily", "exchange": "TSX", "currency": "CAD",
           "as_of": ("%s close" % last_date.isoformat()) if last_date else None,
           "universe": len(symbols), "scanned": counts["scanned"], "failed": nfailed,
           "source": "yahoo", "filters": {"min_price": a.min_price, "min_volume": a.min_volume},
           "note": NOTE, "hits": hits}
    if not a.no_write:
        write_text_or_json(a.out, json.dumps(doc, indent=2) + "\n")
    if a.json:
        print(json.dumps(dict(doc, counts=counts, seconds=round(time.time() - t0, 1)), indent=2))
        return 0 if hits else 1
    local = to_toronto(now)
    print("TSX daily scan, %s Toronto time, closes through %s (Yahoo, daily closes only, delayed)."
          % (local.strftime("%a %Y-%m-%d %H:%M"), last_date.isoformat() if last_date else "nothing"))
    print("Fetched %d of %d charts%s. %d passed the liquidity filter (C$%g+ and %s+ shares)%s; %d scanned."
          % (counts["fetched"], len(symbols),
             (" (%d failed or had no data)" % nfailed) if nfailed else "",
             counts["fetched"] - counts["illiquid"], a.min_price, "{:,}".format(a.min_volume),
             (", %d had under %d days" % (counts["short"], MIN_DAILY_BARS)) if counts["short"] else "",
             counts["scanned"]))
    if hits:
        per = [(k, sum(1 for h in hits if k in h["setups"])) for k, _ in SETUPS]
        print("%d chart%s matched a rule: %s." % (len(hits), "" if len(hits) == 1 else "s",
                                                 ", ".join("%d %s" % (n, LABEL[k]) for k, n in per if n)))
        print("Most traded first (price x volume):")
    else:
        print("No chart matched a rule.")
    for h in hits[:a.show]:
        print("  %-8s C$%9.2f  RSI %5.1f  %s" % (h["symbol"], h["price_cad"], h["rsi"] or 0,
                                                ", ".join(LABEL[t] for t in h["setups"])))
    if len(hits) > a.show:
        print("  ... and %d more in the watchlist (--show N for more)." % (len(hits) - a.show))
    if not a.no_write:
        print("Wrote %s." % a.out)
    print(NOTE)
    return 0 if hits else 1


def main(argv=None):
    """Command-line entry point. Returns the process exit code."""
    ap = argparse.ArgumentParser(description="TSX Chart Scanner: daily setups on Toronto-listed stocks.")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("universe", help="download the TSX directory -> %s" % DEFAULT_UNIVERSE)
    p.add_argument("--include", help="also keep: etf, cdr (comma-separated). Stocks are always kept.")
    p.add_argument("--out", default=DEFAULT_UNIVERSE)
    p.add_argument("--no-write", action="store_true")
    p.add_argument("--pause", type=float, default=PAUSE)

    p = sub.add_parser("daily", help="setups from daily closes")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--symbols", help="comma-separated TSX tickers (RY,TD,BBD.B) instead of the universe")
    g.add_argument("--watchlist", metavar="FILE", help="a watchlist JSON from this tool or a ticker list")
    p.add_argument("--universe", default=DEFAULT_UNIVERSE)
    p.add_argument("--limit", type=int, help="scan only the first N symbols")
    # TSX defaults are lower than the US ones (US: $5 and 1,000,000 shares):
    # the Canadian market is smaller and many solid names trade < 1M shares a day.
    p.add_argument("--min-price", type=float, default=2.0, help="minimum last price in CAD (2)")
    p.add_argument("--min-volume", type=int, default=100000, help="minimum last-session volume (100,000)")
    p.add_argument("--out", default=DEFAULT_OUT)
    p.add_argument("--no-write", action="store_true")
    p.add_argument("--pause", type=float, default=PAUSE)
    p.add_argument("--show", type=int, default=40, help="hits to print (all are written)")
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--json", action="store_true")

    a = ap.parse_args(argv)
    if not a.cmd:
        ap.print_help()
        return 1
    try:
        return {"universe": cmd_universe, "daily": cmd_daily}[a.cmd](a)
    except ScanError as e:
        print("scan_tsx.py: %s" % e, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("scan_tsx.py: stopped", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
