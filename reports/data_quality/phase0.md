# Phase 0 source data audit

The 16 tracked CSVs contain 5,866,806 rows. All files cover **2021-10-22 00:00:00 through 2026-10-22 23:55:00**, inclusive, as written in the source. The timezone, whether timestamps label the start or end of a bar, and the volume unit are undocumented. The auxiliary note in `data/nvm` says “from 4th jan 2021 to today.” The observed CSV timestamps give the coverage above.

The header in every CSV is `time,open,high,low,close,volume`. Each timestamp is a calendar-valid, timezone-naive `YYYY-MM-DD HH:MM:SS` value. The other five columns are decimal text parsed as finite numbers. Every timestamp lies on the five-minute wall-clock grid and every file's modal adjacent interval is 300 seconds. The filenames, OHLC fields, and cadence establish that these are aggregated M5 quote-side bars. Historical tick bars and tick imbalance bars require individual events, so experiments E3 and E6 are **BLOCKED**.

## Coverage and gap diagnostics

Each row summarizes one instrument. BID and ASK have identical timestamp sets for each instrument.

| Instrument | Rows per side and matched BID/ASK bars | Cadence breaks per side | Unobserved 24-hour M5 slots per side | Longest interval between observations |
| --- | ---: | ---: | ---: | --- |
| EURUSD | 372,919 | 353 | 153,257 | 72 h 05 m |
| GBPUSD | 374,258 | 352 | 151,918 | 72 h 05 m |
| USDCAD | 374,172 | 396 | 152,004 | 72 h 05 m |
| USDCHF | 373,864 | 480 | 152,312 | 72 h 05 m |
| USDJPY | 374,329 | 336 | 151,847 | 72 h 05 m |
| USOIL | 354,428 | 1,362 | 171,748 | 73 h 25 m |
| XAGUSD | 354,580 | 1,420 | 171,596 | 73 h 10 m |
| XAUUSD | 354,853 | 1,299 | 171,323 | 73 h 05 m |
| Total | 2,933,403 | | | |

A cadence break is an interval greater than 300 seconds between consecutive observed, distinct on-grid timestamps. An interval of 900 seconds contains two unobserved slots. Counts span calendar time, including periods when an instrument may be closed. A documented timezone and instrument-specific session calendars are needed to separate closures from missing in-session bars. The audit does not interpolate, forward-fill, or trim observations.

## Validation and quote alignment

- No malformed rows, nonnumeric or non-finite values, duplicate timestamps or parsed records, out-of-order timestamps, off-grid timestamps, nonpositive prices, invalid OHLC envelopes, or negative volumes were found.
- The five FX instruments each have 13 zero-volume rows per quote side, for 130 total. The other instruments have none. Zero volume remains an observation with an undocumented interpretation.
- Exact timestamp alignment yields 2,933,403 matched BID/ASK bar pairs and zero unmatched timestamps or ambiguous matches. A hypothetical duplicate timestamp stays in the timestamp coverage count and is excluded from comparison, so the spread calculation never selects an arbitrary duplicate.
- The audit calculates separate same-bar open and close spreads as ASK minus BID in native price units using binary floating-point arithmetic. All compared spreads are nonnegative. EURUSD has five zero open spreads and four zero close spreads. No other zero spreads were found. The audit compares unique shared timestamps with valid OHLC and nonnegative volume, while grid violations are counted separately. All matched timestamps in the current data are on-grid.
- Bar opens and closes are spread proxies because their exact quote-event times are not available. BID and ASK highs or lows may occur at different times within the bar. Their difference cannot establish a contemporaneous spread or rule out intrabar crossings.

## Integrity and reproduction

The [source manifest](source_manifest.json) records the SHA-256 hash, byte count, and Git blob ID for each CSV and a complete diagnostic summary. All CSV bytes match Git blobs in the audited upstream `main` snapshot `b0208cf45fbe6398ae54490f47a1f589a8f72569`.

Run from the repository root with Python 3.11+ and Git. The script reads data and writes JSON to standard output. Git checkout filters that change bytes, including newline conversion on Windows, can produce an integrity mismatch. Reproduce against a checkout that preserves the source blob bytes.

```sh
python scripts/audit_data.py --source-commit b0208cf45fbe6398ae54490f47a1f589a8f72569
```
