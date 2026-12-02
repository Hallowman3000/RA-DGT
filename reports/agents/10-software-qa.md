# Agent 10 · Software quality assurance

**Assigned task** — Establish Phase 1 test and CI infrastructure and independently validate the Phase 0 audit interface.

**Files inspected** — `scripts/audit_data.py`, `reports/data_quality/source_manifest.json`, `.gitattributes`, the tracked `data/` tree, and Git history at the Phase 0 baseline.

**Files modified** — `pyproject.toml`, `requirements-dev.txt`, `.github/workflows/research-checks.yml`, `tests/test_audit_data.py`, `tests/test_data_manifest.py`, and this report.

**Research references used** — The repository source-identity contract and the agent's audit interface. The financial research papers fall outside these infrastructure checks.

**Implementation decisions** — Use independently authored synthetic quote bars and a temporary Git repository to test byte-level mismatch detection, timestamp parsing, alignment, and data quality flags. Use Hypothesis to vary quote offsets and test ASK minus BID spreads. Compare manifest blob IDs with both the cited commit tree and current HEAD. In CI, skip materializing the historical CSVs via partial clone and sparse checkout. For pull requests, also compare the complete `data/` tree with the base tree.

**Assumptions** — Checks run inside a Git checkout with the source commit available. External package installation is required for developer checks. CI targets Python 3.11 and 3.12 on Ubuntu and Windows.

**Tests executed** — Installed development dependencies in an isolated Linux Python 3.12.14 environment and ran `pip check`, Ruff, and pytest with coverage. Verified via `git ls-files --eol -- data` that all 16 working and indexed CSV files have LF payloads and `attr/-text`. The source mutation test verified a nonzero CLI result and confirmed the mutated fixture remained intact.

**Tests passed** — Six pytest cases, including the Hypothesis spread property, passed. The suite reported 99% statement coverage for the audit script. Ruff and dependency validation passed.

**Tests failed** — None in the final local run.

**Failure severity** — No P0 or P1 failures found in the exercised QA scope.

**Reproduction**

```sh
python -m pip install -r requirements-dev.txt
python -m pip check
python -m ruff check scripts tests
python -m pytest --cov=scripts --cov-report=term-missing
```

**Recommended corrections** — No Phase 1 code corrections pending from this pass. Extend tests with independent numerical oracles, future-information leakage checks, and synthetic end-to-end experiments as the corresponding modules are implemented.

**Unresolved limitations** — Hosted Actions, Python 3.11, and Windows remain unverified locally. Dependency ranges were resolved and tested on the current Linux Python 3.12 instance. Hosted branch protection remains unverified. The audit CLI entry-point guard is outside local statement coverage because tests call its main function directly. Later phase model, execution, performance, and leakage checks await their subject modules.

**Final status** — PASS for the Phase 1 local QA scope.

## Later-phase integration checks

The Agent 10 subagent also updated the CI cache inputs and sparse checkout for the research dependencies, source modules, configuration and dashboard. The pull request guard now compares tracked CSV and export JSON paths, allowing the explicitly authorized removal of non-dataset placeholder files. CI still uses only small inputs. Both configurations continue to use Git tree references for canonical integrity checks.

The independent integration checks in `tests/test_experiment_audit.py` use in-memory DuckDB quotes and test doubles for fitting. They verify shared training inputs are strictly train-only, fit results and feature blocks remain available for both model arms, validation and test runs stay separate, causal filtered traces are written, fold errors reject duplicate or overlapping test windows, and paired uncertainty is reproducible. Four targeted cases passed, including a seeded toy fold that runs both real model fitters and the simulation through trace publication. Initial review identified a P1 generator-reuse hazard in training and trace creation. The orchestrator corrected materialization and the full fold check passed. The native Agent 05 and 07 reports record independent numerical and accounting tests separately.

Run `python -m pytest -q tests/test_experiment_audit.py` to reproduce the targeted integration checks. The isolated full suite passed all 50 tests and reported 86% combined statement coverage for the audit script and research modules. The ingestion tests in `tests/test_ingestion_audit.py` exercise tiny simulated Git-tracked inputs and cover successful pairing, portable DuckDB publication, lineage hashes, gap and locked-spread preservation, source tamper, and invalid quote detection. Ruff and dependency validation passed. Hosted operating systems and branch protection remain unverified.

The NumPy 2.5 environment emitted an upstream hmmlearn deprecation warning during fitting. No assertions failed.
