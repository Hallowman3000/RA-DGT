# Issue register

| ID | Severity | Status | Finding and disposition |
| --- | --- | --- | --- |
| DATA-001 | P1 | BLOCKED | Historical E3 and E6 require suitable raw tick observations. The tracked sources are aggregated M5 quotes. M5 research and synthetic sampling tests can proceed independently. |
| DATA-002 | P1 | BLOCKED for calendar-sensitive research | The eight exports supply instrument default timezone and schedules with explicit local times. CSV lineage remains unverified. Keep CSV labels naive and use export metadata for instrument context. Calendar-sensitive interpretation remains gated. |
| DATA-004 | P2 | OPEN | The export catalogs omit CSV bar label convention and volume units. The pilot uses explicit conservative close availability and excludes volume features. |
| REF-001 | P2 | OPEN | The supplied reading companion is independently paraphrased and disclaims book access. Use it as secondary material and retain the limitation on exact chapter reproduction. |
| DATA-003 | P2 | RESOLVED | Removed the two obsolete placeholder files as requested. Audited CSV coverage is unchanged. |
| ARCH-09-01 | P1 | RESOLVED | Require one qualified tick source for both sampling arms, common execution and marks, and matched eligibility. |
| ARCH-09-02 | P1 | RESOLVED | Specify causal partial-block HHMM updates and prevent coarse blocks from crossing fold boundaries. |
| ARCH-09-03 | P1 | RESOLVED | Lock holdout membership and estimate paired differences on common support without post-hoc exclusions. |
| ING-01 | P1 | RESOLVED | Publish the derived artifact directory only after creating and validating its portable DuckDB view. Independent fault injection verified the fix. |
| ING-02 | P1 | RESOLVED | Bind the produced Parquet SHA-256 to the manifest and reject digest mismatches before running experiments. |
| SIM-01 | P0 | RESOLVED | An empty prefix in a gated strategy must stay disabled. Use a separate mode for an ungated baseline, with an independent prefix regression. |
| UI-01 | P1 | RESOLVED | Order trace sampling and retain terminal observations. The dashboard identifies samples and reports malformed artifacts. |
| MODEL-01 | P1 | BLOCKED | The frozen E5 fit reached the iteration limit in both restarts for all 16 fold and instrument combinations. A separate training-only probe and a new holdout with a larger fixed budget converged. The 80-iteration pilot remains blocked. |

Availability and provenance findings gate the specific affected experiments.
