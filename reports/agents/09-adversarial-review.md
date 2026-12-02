# Agent 09 — Independent adversarial review

**Final status: PASS for Phase 1 design and test scaffold.**

- **Assigned task** — Independently review the research architecture, acceptance gates and test scaffold. Challenge causal timing, mathematical dependencies, market assumptions and historical experiment comparability.
- **Files inspected** — `docs/architecture.md`, `docs/roadmap.md`, `references/README.md`, `AGENTS.md`, `agents/roles/README.md`, `README.md`, `reports/failures/README.md`, `pyproject.toml`, `requirements-dev.txt`, `.github/workflows/research-checks.yml`, `.gitignore`, `.gitattributes`, `scripts/audit_data.py`, the two Phase 1 test modules and the source manifest.
- **Files modified** — This report only.
- **References checked** — Oelschläger and Adam (2020), arXiv v1 §§2.1–2.3, 3 and 4, and Chen, Chen and Jang (2025), arXiv v1 §§1.2, 2 and 3.1, from the supplied PDFs. The López de Prado book chapters could not be independently inspected from supplied materials.
- **Review decisions and assumptions** — Treat every reported timestamp as timezone-naive, and require the bar-availability assumption to precede decisions and fills. Require paper-form and M5 likelihoods to declare their observations and supported comparisons. Treat simulated exposure as bounded hypothetical quote-currency inventory. TIB comparisons need a qualified tick stream and synchronized common execution support. Current historical sources are aggregated bars.

## Findings and correction cycle

| Finding | Severity | Disposition after cycle 1 |
| --- | --- | --- |
| ARCH-09-01 | P1 | Resolved. Overlapping dates alone do not control for source or execution effects in TIB comparisons. Updated design requires same-source tick and time-bar signals, common fill and mark feed and locked support. Legacy M5 comparisons remain descriptive if controls are unavailable. |
| ARCH-09-02 | P1 | Resolved. The initial draft did not specify the causal coarse transition, partial-block prefix update or handling of shared evidence. Updated design uses a completed coarse posterior carried forward once, available fine observations only, and a defensible separate coarse emission when available. It explicitly addresses fold boundaries and retains distinct retrospective output. |
| ARCH-09-03 | P1 | Resolved. The initial design did not require paired outcome definitions and locking independent of test outcomes. Updated design predeclares common support, paired effects and resampling, and labels reused holdouts exploratory. It also carries current cash and inventory across reset events and subjects any rebalance to ordinary fill constraints. |

I independently re-read the corrected sections. No P0 or P1 design finding remains open for Phase 1. Later implementations still require independently executed mathematical, leakage and accounting checks.

## Checks executed and outcomes

- Linux Python 3.12.14. Dependency verification and Ruff passed. Six pytest tests passed, zero failed, with 99% line coverage of the audit script.
- Reviewed the pull-request tree integrity gate and the manifest pointer test. The pointer test checks all 16 CSV Git blobs without loading them. A synthetic byte mutation produced a nonzero audit exit. `git diff --exit-code origin/main -- data` succeeded. The CSV `text` attribute is unset, which preserves working tree bytes when Git would otherwise normalize line endings.
- Independent synthetic HHMM thought experiment evaluated by explicit path enumeration. Outer prior was `(0.6, 0.4)`; outer transition rows were `(0.8, 0.2)` and `(0.3, 0.7)`. Fine priors were `(0.7, 0.3)` and `(0.2, 0.8)`; fine transition matrices were `((0.9, 0.1), (0.2, 0.8))` and `((0.4, 0.6), (0.1, 0.9))` respectively. Bernoulli success probabilities were `(0.8, 0.4)` and `(0.6, 0.2)`. In block one the fine sequence was `(1, 0)` and the coarse event likelihoods `(0.5, 0.9)` became available at completion. In block two only its first fine value, `0`, was available. The first coarse-state probability was approximately 0.784615 at the first event and 0.452539 at block completion. The second block prefix likelihood was 0.0664704 from both nested recursion and the sum over both coarse state paths and all fine paths. This validates a design counterexample for hindsight replacement and establishes expected numbers for a later model test.

## Reproduction and limitations

From the checkout, install `requirements-dev.txt`, run `python -m pip check`, `python -m ruff check scripts tests`, `python -m pytest --cov=scripts --cov-report=term-missing` and `git diff --exit-code origin/main -- data`. To reproduce the synthetic example, enumerate both coarse states per block and both fine states per available event, multiply their respective prior, transition and observation masses, and sum over full compatible paths. Exclude the coarse factor until its event is available.

Historical E3 and E6 remain BLOCKED. Source timezone, session calendars and quote timestamp semantics remain unresolved. Remote Actions and Windows execution were unrun on this machine. There is no historical outcome or implementation correctness claim from this design review.
