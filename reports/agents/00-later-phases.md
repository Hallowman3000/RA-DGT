# Agent 00 · Later-phase orchestration

- **Assigned task** — Continue Phases 2–12, preserve canonical data, integrate independent findings, and distinguish software verification from historical evidence.
- **Files inspected and modified** — Reviewed the original source and latest `main`, the eight instrument exports, research references, model and simulation code, tests, CI, and independent reports. Authored the historical runner, experiment configurations, dashboard, integration documentation, and issue register updates. Synced the local phase branch to `1999cc4` and removed only two obsolete placeholder files. No remote writes.
- **References used** — The two arXiv v1 papers, the supplied Financial Machine Learning Knowledge Base, the source and export manifests, and independent review reports. The supplied guide identifies itself as a paraphrased reading companion.
- **Implementation decisions** — Maintain one local branch with disjoint file ownership and independent review. Rebuild missing Parquet from audited CSVs. Attach provider metadata without relabeling source timestamps. Leave generated data and reports containing full run artifacts under ignored `artifacts/`. Use delayed next-quote historical executions with finite cash and inventory.
- **Test evidence** — 50 local tests passed, 0 failed, 86% statement coverage for the scripts and package. Dependencies and Ruff passed. Real artifact and synthetic dashboard checks passed. Tracked CSV and provider JSON files match the upstream bytes. Hosted platform checks remain unrun. Local NumPy 2.5 emitted an upstream hmmlearn deprecation warning.
- **Reproduction** — Run the root README commands from the checkout in the virtual environment. The canonical Git provenance is in the Phase 0 manifest and the run summary binds the configuration, implementation, dependencies, and derivative hashes.

| Phase | Disposition | Execution and independent validation |
| --- | --- | --- |
| 2 | PASS | 01 built audited Parquet and DuckDB. 02 independently matched all 2,933,403 rows to the CSVs, checked portability and fault injection. 09 independently checked digest mismatch rejection. |
| 3 | PASS for software | 03 implemented time bars, fixed-count tick bars and synthetic TIB. 05 verified timing, signs, threshold updates and rejection of aggregated observations. Historical E3/E6 are blocked. |
| 4 | PASS | 03 implemented causal M5 returns and block boundaries. 05 checked gaps and releases. 09 independently perturbed future observations on all pilot evaluation windows without changing earlier features. |
| 5 | PASS | 04 implemented HMM. 05 independently verified likelihood, probabilities, filtering and synthetic fit. All 16 frozen historical fits converged. |
| 6 | PASS for software | 04 implemented conditional two-level HHMM with optional separate coarse emissions. 05 independently checked nested likelihood and prefixes. The frozen historical pilot remains gated by optimizer convergence. All eight independent follow-up fits converged with a larger budget. |
| 7 | PASS | 06 built historical static and dynamic grids. 07 independently checked delayed execution, finite accounting, exposure, fees and terminal marks. |
| 8 | PASS | 05 and 07 independently verified mathematical and simulation examples. A P0 causal gate ambiguity was fixed and independently retested. |
| 9 | Scoped | 08 integrated two matched historical folds. 09 independently reproduced 128 substantive result rows, 48 portfolio traces and 6,056 fills. Original pilot E5 is blocked. All four M5 arms completed on eight independent follow-up supports. |
| 10 | Scoped | 08 produced paired block uncertainty and cost sensitivity. 09 reviewed chronological support, look-ahead tests and alternative explanations. The original E5 and both historical TIB comparisons remain gated. Follow-up E5 findings are exploratory. |
| 11 | PASS | 00 built Streamlit and Plotly views. An independent reviewer ran real and synthetic AppTests for all views, including HHMM output from a bounded smoke run, and verified bounded ordered trace sampling. |
| 12 | Scoped | 09 and 10 verified current results and reproducibility. Decisions about unsupported inputs, calendar, nonconvergence, and hosted CI remain explicit in the issue register. |

## Integration findings

The initial ingestion publication and derivative provenance findings, simulation gate finding, and dashboard truncation finding were corrected and independently verified. See the [issue register](../failures/README.md), the [historical pilot report](../experiments/historical-pilot.md), and per-agent reports for details.

Historical evidence does not establish the global research hypothesis. The implementation and reviewed baseline comparisons are usable. Auditable event data is the remaining prerequisite for E3/E6. The separate 2026 E5 follow-up completed with no consistent improvement on the tested supports.
