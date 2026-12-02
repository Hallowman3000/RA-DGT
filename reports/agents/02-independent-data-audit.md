# Agent 02 — Independent data auditor

**Assigned task:** Independently verify the Phase 0 source inventory, provenance, timestamp parsing, gaps, BID/ASK alignment, and bar-level spread arithmetic. Review the Phase 0 audit utility and its manifest.

**Files inspected:** All 16 canonical CSVs, `data/nvm`, Git source blobs, `scripts/audit_data.py`, and `reports/data_quality/source_manifest.json`.

**Files modified:** This report. Independent scan code and outputs were written to temporary files outside the checkout.

**Research references used:** The source CSV bytes, Git commit `b0208cf45fbe6398ae54490f47a1f589a8f72569`, and Python standard-library CSV, datetime and digest handling. Literature was outside this source-verification task.

**Implementation decisions and assumptions:** Independently parsed strict CSV rows as one ISO-like timestamp and five finite numeric fields. Checked positivity and OHLC ordering, nonnegative volume, uniqueness, monotonicity, and alignment to the five-minute clock. Compared SHA-256 of working files with the SHA-256 of bytes emitted by Git. Used a separate two-stream timestamp merge to compute ASK minus BID on matching open and close fields. Treated timestamps as timezone-naive and bar-level differences as spread proxies with unknown quote synchronization.

## Tests

| Check | Result |
| --- | --- |
| Inventory, header, field count, numeric and OHLC/volume checks | PASS — 16 files and 5,866,806 valid rows |
| SHA-256 of working bytes against Git blob contents | PASS — all 16 files matched |
| Timestamp parse, uniqueness, ordering, five-minute grid and cadence | PASS — every file spans 2021-10-22 00:00:00 to 2026-10-22 23:55:00; no repeated, out-of-order or off-grid time labels |
| Timestamp-key BID/ASK merge | PASS — 2,933,403 matched pairs; zero unmatched keys |
| Open and close ASK-minus-BID arithmetic | PASS — zero negative proxies; EURUSD has five zero opens and four zero closes |
| Adversarial timestamp join | PASS — a synthetic pair with one unmatched key per side and a duplicated shared key excluded both unmatched keys and the ambiguous shared key from spread calculation |
| Adversarial CSV and mutated-source fixture | PASS — repeated timestamps, exact duplicate records, malformed fields, zoned and off-grid labels, out-of-order observations, invalid numbers and OHLC, grid gaps and a post-commit byte change were detected |
| Agent 01 manifest reconciliation | PASS — the final manifest at `b0208cf45fbe6398ae54490f47a1f589a8f72569` agrees with the independent file hashes, counts, cadence, gaps, matched keys and tested spread summaries |
| Source data modification check | PASS — Git diff and status for `data/` remained clean |

Observed gaps of more than five minutes number 336–1,420 per file. They correspond to 151,847–171,748 unobserved slots per file on a continuous five-minute grid. These counts include periods when instruments may have been closed. Median close spread proxies in source price units were 0.00003 EURUSD, 0.00009 GBPUSD, 0.00013 USDCAD, 0.00010 USDCHF, 0.006 USDJPY, 0.05 USOIL, 0.03 XAGUSD, and 0.4 XAUUSD.

**Failures and severity:** No failed source checks. An initial synthetic assertion expected one nonpositive row while the fixture contained two. The corrected fixture isolated the invalid-OHLC and nonpositive-price cases and passed. P2 metadata discrepancy: `data/nvm` describes a January 2021 start, but every CSV starts in October 2021. Retain the original note and use the validated CSV limits in all research outputs.

**Reproduction:** Run `python scripts/audit_data.py --source-commit b0208cf45fbe6398ae54490f47a1f589a8f72569` from the repository root. For a cross-check, stream `git show b0208cf45fbe6398ae54490f47a1f589a8f72569:<path>` and the working file through SHA-256 and compare the digests. Independently merge each ordered BID and ASK CSV by the literal time label, then subtract corresponding open and close fields.

**Recommended corrections and unresolved limitations:** Preserve original time labels and gaps. Obtain authoritative timezone, bar-label convention, volume definition and instrument-session metadata before using those fields to make session or bar-availability claims. Phase 2 should verify derived-data join and lineage behavior when implemented. Historical tick imbalance experiments E3 and E6 remain blocked because the canonical rows are aggregated M5 bars.

**Final status:** PASS for the Phase 0 source audit; Phase 2 ingestion and later experiment readiness remain pending.
