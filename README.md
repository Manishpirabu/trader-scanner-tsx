# trader-scanner-tsx

A Claude Code skill that scans stocks on the **Toronto Stock Exchange (TSX)**
for chart setups on daily closes: 20-day closing-high breakout, bull flag,
reclaimed the 20-day average, oversold (RSI under 30) and oversold bounce.

It is a TSX companion to `trader-scanner` from
[Jakeschincariol/day-trader-skill](https://github.com/Jakeschincariol/day-trader-skill)
and uses the same setup rules. The code here is a separate, standalone script
(Python standard library only).

## Install

Copy this folder to your personal skills folder:

- Windows: `%USERPROFILE%\.claude\skills\trader-scanner-tsx\`
- macOS / Linux: `~/.claude/skills/trader-scanner-tsx/`

Then start a new Claude Code session and type `/trader-scanner-tsx`.

## Run it directly

```bash
python scan_tsx.py universe                     # TSX directory -> trader/universe-tsx.txt
python scan_tsx.py daily                        # scan -> trader/watchlist-tsx.json
python scan_tsx.py daily --symbols RY,TD,SHOP,BBD.B
python scan_tsx.py universe --include etf,cdr   # also ETFs/funds and CDRs
```

## Data

- Symbol list: the JSON behind tsx.com's company search (unofficial, may change).
- Prices: Yahoo Finance daily bars (free, unofficial, delayed), in CAD.
- TSX Venture is not covered; intraday scans are not included.

## Data terms (read before use)

This tool fetches data from Yahoo Finance and tsx.com. Both sources' terms may
prohibit automated access and reuse of their data, and the author has no
permission from either. You run it at your own risk, for personal, low-volume
use only. Do not redistribute the data. See [DISCLAIMER](DISCLAIMER.md).

## Disclaimer

**Education and tooling only, not financial advice.** A scan is a list of charts
that match a rule, not a list of stocks to buy. Investing involves risk, including
the loss of all money invested. Read the full [DISCLAIMER](DISCLAIMER.md) before use.

This project is independent and not affiliated with or endorsed by TSX Inc.,
TMX Group, Yahoo or Anthropic. Market data is fetched by your own computer from
third parties whose terms of use apply to you; this repository contains no market data.

## License

[MIT](LICENSE), provided "as is" without warranty. Setup rules derived from
[day-trader-skill](https://github.com/Jakeschincariol/day-trader-skill) (MIT);
see [NOTICE](NOTICE.md).
