# Agent 07 · Independent simulation and risk review

**Assigned task** — Independently verify key accounting and timing properties of the historical grid simulation and risk summary. Agent 05/10's native subagent performed this separate review. The author is a different agent.

**Files inspected** — `src/radgt/simulation.py`, `src/radgt/risk.py`, and `docs/architecture.md`.

**Files modified** — `tests/test_simulation_audit.py` and this report.

**Research references used** — The project's historical execution contract, with an independent synthetic ledger as the numerical oracle.

**Implementation decisions and assumptions** — Independently compute a turn from cash to filled inventory and back to cash at known BID and ASK points, applying separate fees. Compare every mark, executable-side prices, trigger times, decision availability, realized and unrealized P&L, and drawdown. Inspect incentive and marking rules for grid resets and evaluate a rapidly falling toy series with no eligible last-window fill.

**Tests executed and passed** — Two independent pytest cases passed.

**Tests failed** — None in the final targeted run.

**Failure severity and recommended corrections** — No P0 or P1 accounting findings. Check gap handling remains documented consistently across experiment variants. A fill at the next observed bar is an explicit discrete assumption and may be separated from its originating trigger by a source gap.

**Reproduction**

```sh
python -m pytest -q tests/test_simulation_audit.py
```

**Unresolved limitations** — Quotes and timing are synthetic here. The review verifies software ledger arithmetic under the declared convention. Exchange, broker, intrabar execution, and instrument settlement behavior remain outside the simulation.

**Final status** — PASS for the reviewed accounting and timing behavior.
