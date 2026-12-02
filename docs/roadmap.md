# Development roadmap and acceptance gates

Each later phase requires an independent reviewer, tested reproduction steps, an issue severity assignment and an explicit integration disposition.

| Phase | Deliverable | Gate and planned review |
| --- | --- | --- |
| 0 | Checkout, source manifest and quality report (00, 01) | 02 independently checks hashes, coverage, schema, cadence, duplicates, alignment, invalid values and quote crossings. Document actual gaps and unresolved source metadata. |
| 1 | Architecture and contracts, role definitions, project scaffold, CI and tests (00, 10, 12) | Independent architectural review traces all contracts into acceptance gates, checks leakage and accounting assumptions, and reruns local scaffold checks. E3 and E6 explicitly blocked. |
| 2 | Reproducible Parquet and DuckDB ingestion (01) | 02 verifies source immutability, exact joins, deterministic keyed content, exclusion counts and provenance through a rebuild. |
| 3 | Time bars, standard tick bars, synthetic TIB tests (03) | 05 validates ordered event grouping on hand-computed sequences and confirms the public tick API rejects OHLC inputs. Report historical TIB blocked. |
| 4 | Causal fine and coarse feature inputs (08) | 09 confirms time availability and train-only fitting with future perturbation and boundary tests. |
| 5 | Ordinary HMM baseline (04) | 05 verifies likelihood by finite enumeration, filtered state output, stochastic matrices, synthetic recovery up to permutation and convergence handling. |
| 6 | Two-level HHMM (04) | 05 verifies coarse selections cause different fine processes, independently checks nested likelihood and partial-block causality, and reproduces convergence diagnostics. |
| 7 | Finite historical grid and dynamic reset simulation (06) | 07 verifies costs, long-only bounded exposure, timing, cash and inventory identities, gaps, terminal equity and no synthetic intrabar fill path. |
| 8 | Independent simulation and mathematical audits (05, 07) | 09 reruns hand-solvable examples and confirms correction of all P0 and P1 issues before integration. |
| 9 | Comparable historical E1, E2, E4 and E5 runs (08) | 09 verifies matched evaluation periods and costs, immutable recorded configuration, comparison controls, and blocked E3/E6. |
| 10 | Walk-forward evaluation, uncertainty and adversarial testing (08, 09, 10) | Independently verify fold separation, disjoint selection and final holdout, sensitivity, metric math, reproducibility and contributions by period and instrument. |
| 11 | Lazy, bounded dashboard (11) | 10 tests cold starts and missing artifacts, validates bounded query results, and checks historical/synthetic, retrospective/filtered and blocked statuses. |
| 12 | Final independent audit and reproduction (09, 10, 12) | A nonauthor reruns selected runs from immutable inputs, reconciles artifacts with manifests, verifies the global acceptance criteria, and reports negative results and unresolved issues. |

Use independent implementation and review reports, record failures in the centralized register, and cap correction at three attempts per review cycle. A P0/P1 finding prevents integration. Approval requires evidence from the reviewer plus integration tests. Record policy or data prerequisites as BLOCKED and distinguish them from unexpected test failures.

CI should use enough synthetic data to detect dependency, integrity, logic, regression, mathematical and leakage errors. Large historical audits run explicitly against the canonical checkout. Apply source integrity checks to the versioned hash manifest and verify full file hashes during a deliberate audit. Record CI execution separately from local checks and only describe protected-branch features if verified.
