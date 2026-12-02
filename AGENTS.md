# RA-DGT contributor instructions

The phase roadmap governs implementation scope and review gates. This repository is for finite historical research and synthetic software validation. Keep simulations unleveraged and exclude live execution, broker integration and martingale sizing.

## Source data and research

- Treat the tracked CSV files in `data/` as immutable. Preserve filenames, bytes and history. Never overwrite, delete, duplicate or silently interpolate them.
- Record each source SHA-256 and source Git commit in data provenance. Keep generated Parquet, DuckDB and caches outside the source directory.
- Preserve timestamp semantics and document timezone evidence, unmatched BID and ASK records, and gaps. Use only observations available at decision time.
- Historical tick and tick imbalance experiments require genuine event-level input. E3 and E6 remain BLOCKED with the current M5 data. Synthetic ticks are for software validation only.
- Distinguish published methods from experimental adaptations. Verify citations against available references and record access limitations.
- Use chronological splits and walk-forward evaluation. Reserve the final test segment before model selection. Record negative and inconclusive findings.

## Agent coordination and acceptance

Use native specialized subagents when available. Assign explicit file ownership and use local branches or worktrees as supported. The orchestrator coordinates integration. Preserve remote main and Git history. Never push or merge remotely without authorization.

Before implementation, record requirements and acceptance criteria. The author runs developer checks, and a different agent independently reviews the work and runs relevant adversarial checks. Record findings, return defects to the author, and independently retest fixes. Limit automated correction to three attempts per review cycle. Run integration tests before the orchestrator approves the phase.

P0 and P1 findings block integration. Record unresolved critical issues as BLOCKED. Save structured reports in `reports/agents/` and update `reports/failures/README.md`. For roles, severity definitions and the report template, see [agent roles](agents/roles/README.md).
