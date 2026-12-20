---
name: trader-scanner-tsx
description: >-
  TSX Chart Scanner. Scans stocks listed on the Toronto Stock Exchange for
  chart setups on daily closes: 20-day closing-high breakout, bull flag,
  reclaimed the 20-day average, oversold (RSI under 30) and oversold bounce,
  the same rules as trader-scanner. Builds the TSX list from tsx.com's
  company directory (common shares, class shares and trust/REIT units;
  ETFs and CDRs optional; preferreds, debentures, warrants and US-dollar
  lines left out), fetches free delayed Yahoo daily bars (RY.TO, BBD-B.TO)
  and writes trader/watchlist-tsx.json. Prices in CAD. Use when the user says
  "scan the TSX", "scan the Canadian market", "Toronto stocks", "what is
  breaking out in Canada", "oversold Canadian stocks", "TSX watchlist", or
  names TSX tickers like RY, TD, SHOP, ENB or BBD.B.
argument-hint: "[universe | daily] [--symbols RY,TD] [--include etf,cdr]"
---

# trader-scanner-tsx

The TSX version of `trader-scanner`. It reads free daily charts of
Toronto-listed securities and lists the ones that match a rule. A scan is a
list of charts that match a rule, not a list of stocks to buy, and a setup
on a chart is not a prediction.

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this SKILL.md lives).
On Windows the command is usually `python`, elsewhere `python3`.

```bash
python "${CLAUDE_SKILL_DIR}/scan_tsx.py" universe                     # -> trader/universe-tsx.txt
python "${CLAUDE_SKILL_DIR}/scan_tsx.py" universe --include etf,cdr   # also ETFs/funds and CDRs
python "${CLAUDE_SKILL_DIR}/scan_tsx.py" daily                        # -> trader/watchlist-tsx.json
python "${CLAUDE_SKILL_DIR}/scan_tsx.py" daily --symbols RY,TD,SHOP,BBD.B,AP.UN
python "${CLAUDE_SKILL_DIR}/scan_tsx.py" daily --min-price 5 --min-volume 250000 --show 80
```

Flags for `daily`: `--symbols`, `--watchlist FILE`, `--universe FILE`,
`--limit N`, `--min-price` (CAD, default 2), `--min-volume` (default
100,000 shares), `--out`, `--no-write`, `--show N`, `--json`, `--quiet`.
Exit code 0 when something matched, 1 when nothing did or it could not run.

## What it reads and writes

| file | what |
| --- | --- |
| `trader/universe-tsx.txt` | written by `universe`: one `SYMBOL\|Company\|kind` a line |
| `trader/watchlist-tsx.json` | written by `daily`: `as_of`, counts, `hits[]` with `symbol` (TSX form, e.g. BBD.B), `yahoo` (BBD-B.TO), `setups`, `price_cad`, `rsi`, `volume` |

It uses its own file names so it never overwrites the US scanner's
`trader/watchlist.json`.

## The universe

From `https://www.tsx.com/json/company-directory/search/tsx/^<A-Z, 0-9>`
(the JSON behind tsx.com's company search; unofficial, may change). Each
instrument is classified:

1. Out: preferreds (`.PR.x`, `.PF.x`), debentures (`.DB`), warrants (`.WT`),
   rights (`.R`, `.RT`), US-dollar lines (`.U`), anything with two suffixes.
2. Allowed tickers: plain (`RY`), one class letter (`BBD.B`, `GIB.A`) or
   trust/REIT units (`AP.UN`).
3. `cdr` when the name says CDR (US companies traded in CAD).
4. `.UN` units are `stock` unless the name says ETF: income trusts such as
   BPF.UN are businesses even though their names say "Fund". A few
   closed-end funds slip in this way.
5. `etf` when the name says ETF, Fund, Portfolio or Index.
6. Everything else is `stock`.

Default keeps `stock` only; `--include etf,cdr` adds the others. TSX Venture
(TSXV) is not covered.

## The daily scan

Yahoo's spark endpoint, 20 symbols a request, 3 months of daily closes.
About 730 TSX stocks take 37 requests and roughly 25 seconds. Today's bar is
left out until 4:00 PM Toronto time. Liquidity comes from the last price and
last session volume. Rules (on closes, same arithmetic as trader-scanner):

| setup | the rule on closes |
| --- | --- |
| `breakout_20d` | the last close is above every close of the 20 sessions before it |
| `bull_flag` | up more than 10 % over the 10 sessions before the last 5, then the last 5 closes inside a 5 % range |
| `reclaim_ma20` | the close before was under its 20-day average, the last close is above it |
| `oversold` | RSI 14 (Wilder) under 30 |
| `oversold_bounce` | RSI 14 was under 30 the session before and the last close is up |

Hits are listed most traded first (price times volume).

## Steps

1. Once a week or so: `scan_tsx.py universe`.
2. `scan_tsx.py daily`. Tell the user the counts (fetched, liquid, scanned,
   hits), the date of the closes, and the top few by setup.
3. The user picks a chart. For news use the `yahoo` symbol (RY.TO); the US
   skills (trader-news, trader-entry, trader-alerts) were built for US
   tickers and may not handle `.TO` symbols, so say so if they fail.

## Rules

- Say what was scanned: how many symbols, how many charts came back, how many
  were usable, and the date of the closes. Prices are CAD and delayed.
- Say "matched a rule", never "a buy", "a winner" or "a good trade".
- Never print a P&L, a return or a profit figure, never say which stock to buy.
- Education and tooling, not financial advice. Never give personal investment
  advice; if asked where to invest, say so and suggest a registered professional.
- Data is third-party, delayed and may be wrong: tell the user to verify prices
  with an official source before acting.
