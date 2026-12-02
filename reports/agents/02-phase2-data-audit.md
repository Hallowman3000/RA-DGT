# Agent 02 — Phase 2 independent data audit

**Assigned task:** Verify what the instrument exports establish, independently reconcile the canonical inputs with derived output, and investigate unsafe ingestion assumptions.

**Files inspected:** Canonical CSVs, Git ancestry, eight `data/exports/*.json` blobs, historical `data/exports/nvm`, `src/radgt/ingestion.py`, and independently generated Parquet, DuckDB and lineage manifest outputs.

**Files modified:** This report. Independent probes and generated test data belong outside the checkout.

**Research references used:** Canonical CSV rows and instrument exports at Git commit `1999cc4ede8def8e09056653e0b775f5fad4c8a4`. No external dataset was downloaded.

## Metadata and coverage findings

- The CSV intake commit, `25ef6e541a7cac0ac2f53fcdb36a5f07682ed28e`, says “Add data files from decision-tree-based-trading-strat.” It contains no export command, timezone declaration, bar convention or volume specification. The eight JSON exports were added later. The canonical CSV Git blobs are identical at `b0208cf45fbe6398ae54490f47a1f589a8f72569` and `1999cc4ede8def8e09056653e0b775f5fad4c8a4`.
- Every JSON contains an instrument code, `defaultTimezone` of `America/New_York`, one or more date-effective `tradeSchedule` records, holiday intervals, and historical coverage start entries. The TICK history entries contain start timestamps. There are no event rows, prices or event sizes in the JSON; the adjacent `nvm` file is a placeholder.
- The JSON schedules give an independently checkable clue about source time labels. With CSV labels temporarily treated as UTC for this test, 251 of 255 EURUSD Friday-to-Sunday two-calendar-day gaps ended at 16:55 Friday and resumed at 17:00 Sunday in New York. Against a 16:55 Friday / 18:00 Sunday hypothesis, the corresponding results were 233/251 for USOIL, 212/251 for XAGUSD and 241/251 for XAUUSD. EURUSD modal literal boundaries were Friday 20:55 / Sunday 21:00 (166) and Friday 21:55 / Sunday 22:00 (80). This is evidence for a UTC-like label and compatibility with interval-start labeling. It does not establish the export clock or timestamp availability contract. Interpreting the CSV labels as New York times directly conflicts with their modal weekly boundaries under the supplied schedule.
- The weekday schedules and listed holidays remain useful catalog metadata. Holiday entries for FX end at 2026-01-01 22:00 UTC despite canonical coverage through 2026-10-22; the links between these schedules, holiday completeness, the instrument alias and the particular CSV exports remain unverified. Preserve both inputs without automatically identifying missing market observations or localizing timestamps.

**Implementation decisions and assumptions:** Use timezone-aware conversion solely as a hypothesis test. The canonical labels remain naive. Where the distinct opening and closing bar timestamps are absent, any publish-time calculation needs explicit provider evidence or a documented experimental convention. Catalog venue identifiers and price scale do not define the CSV volume units.

**Failure severity and limitations:** DATA-002 remains P1 BLOCKED for calendar-sensitive research. DATA-004 remains open for bar release and volume semantics. E3 and E6 remain BLOCKED until actual raw tick observations are supplied and audited.

## Ingestion validation

| Check | Outcome |
| --- | --- |
| Exact typed values, independent reference | PASS. Compared all 2,933,403 rows from DuckDB, ordered by symbol and timestamp, against directly parsed source pairs. All timestamps, both OHLCV sides and both open/close spread proxies agreed exactly. |
| Parquet and DuckDB equivalence | PASS. Bidirectional `EXCEPT ALL` produced zero differences across all columns. |
| Lineage | PASS. Independently hashed each of the 16 source and eight metadata Git blobs and matched the output manifest. Catalog schedule and history entries agreed with their Git JSON. Provenance leaves the canonical timezone unset and records that no tick input was verified. |
| Repeatability and portability | PASS. Two builds on DuckDB 1.5.6 gave identical Parquet and manifest bytes. The DuckDB catalog remained queryable after the whole artifact directory was moved. |
| Adversarial fixtures | PASS. The valid unordered input produced a sorted exact join and retained a zero close spread. The pipeline rejected unmatched or duplicate keys, crossed spread proxies, timestamps with offsets, off-grid times, impossible dates, negative volume, infinite values and invalid OHLC values. |
| Publication failure and pre-existing destination | PASS after correction. An injected rename failure verified all three files were complete and the staged database was queryable before publication. The failure left neither a public output nor staging residue. An existing destination was rejected and its sentinel file preserved. |
| Source integrity | PASS. Git diff for all canonical CSVs stayed clean through both builds. |

**Failure and correction:** The initial implementation published the directory before creating the DuckDB view, a P1 atomicity defect that exposed an incomplete destination and could block retry. Returned to Agent 01 and resolved in one correction cycle: the database now holds materialized quote rows and the view is created, queried and closed before publication. An initial fault-injection test wrapped the DuckDB connection and disrupted DuckDB's relation binding. The corrected fault injected a failed rename at the publication boundary and passed.

**Reproduction:** From the repository root, install the research requirements and project, then run `python -m radgt.ingestion artifacts/audit-one` and `python -m radgt.ingestion artifacts/audit-two` using fresh destinations with an existing parent. Compare SHA-256 of the two derived Parquet files and manifests. Stream both CSVs per symbol with Python's strict CSV reader and compare every ordered timestamp and numeric field with querying `quotes` in the derived DuckDB database. Compare both directions of `EXCEPT ALL` against `read_parquet`. Compare lineage hashes to `git show <commit>:<path>` byte streams.

**Recommended corrections and unresolved limitations:** Preserve the fixture rejections and publication contract in integration tests. Reconcile instrument aliases and publication semantics with authoritative source export provenance before enabling the blocked calendar-dependent analysis. Binary reproducibility was checked for Parquet and the manifest under the same DuckDB version; DuckDB was checked for content and portability.

**Final status:** PASS for Phase 2 ingestion and lineage under literal timestamp semantics.
