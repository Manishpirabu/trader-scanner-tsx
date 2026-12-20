# Disclaimer

**Please read this before using trader-scanner-tsx.**

## Not financial advice

This software is provided for **educational and informational purposes only**.
It is not investment, financial, legal, tax or trading advice, and it is not a
recommendation or solicitation to buy, sell or hold any security.

- A scan result is a list of charts that match a mechanical rule. It is **not**
  a prediction, a recommendation or a signal to trade.
- The author is **not** a registered investment adviser, dealer, portfolio
  manager or other registrant with any securities regulator, including the
  Canadian Securities Administrators (CSA), any provincial securities commission,
  the Canadian Investment Regulatory Organization (CIRO) or the U.S. SEC.
- Investing and trading involve risk, including the **loss of all money invested**.
  Past price patterns do not guarantee future results.
- Consult a qualified, registered professional before making any investment decision.

## No warranty, no liability

The software is provided "AS IS", without warranty of any kind (see [LICENSE](LICENSE)).
The author is not liable for any loss or damage, including trading or investment
losses, arising from the use of, or reliance on, this software or its output.
You use it entirely at your own risk.

## Data accuracy

The software reads data from third-party sources that it does not control.
Data may be **delayed, incomplete, inaccurate or unavailable** at any time.
Always verify prices and information with an official source before acting on them.

## Third-party data sources and their terms

This software does not include or redistribute any market data. When you run it,
**your own computer** requests data directly from these third parties:

| source | used for | note |
| --- | --- | --- |
| tsx.com company directory (TMX Group) | list of TSX-listed securities | the JSON behind tsx.com's public company search; not an official API |
| Yahoo Finance | daily prices | unofficial, undocumented endpoints |

These sources have their own terms of use, and they may **prohibit this kind of use**:

- **Yahoo's Terms of Service** restrict collecting data from its services by
  automated means such as robots, spiders or scrapers. This software does exactly
  that, and Yahoo does not offer a public finance API. Yahoo may rate-limit, block
  or change its endpoints at any time.
- **TMX / TSX websites** state that their content is copyrighted and their data
  carries licence conditions. Reuse of listed-issuer data may require a licence.

**You are responsible** for reading the current terms of each source and deciding
whether your use is allowed. The author does not have permission from Yahoo, TSX
or TMX to use their data this way. Do not redistribute, publish or sell any data
obtained with this software. Use it only for personal, low-volume research, and
expect it to stop working without notice.

## Trademarks and affiliation

"TSX" and "Toronto Stock Exchange" are trademarks of TSX Inc. "TMX" is a trademark
of TMX Group Limited. "Yahoo" and "Yahoo Finance" are trademarks of Yahoo. "Claude"
and "Claude Code" are trademarks of Anthropic. All other names, tickers and marks
belong to their respective owners and are used only to identify them.

This project is **independent** and is **not affiliated with, endorsed by or
sponsored by** TSX Inc., TMX Group, Yahoo, Anthropic or any company whose
securities appear in its output.
