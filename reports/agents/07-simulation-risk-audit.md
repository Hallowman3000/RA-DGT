# Agent 07 — Independent simulation and risk review

**Assigned task:** Verify cash, inventory, realized and unrealized P&L, spread and fees, mark-to-market and drawdown. Challenge causal order timing, regime gating and behavior around gaps and the experiment end.

**Files inspected:** `src/radgt/simulation.py`, `src/radgt/risk.py`, `src/radgt/experiment.py`, and `tests/test_simulation.py`.

**Files modified:** `tests/test_simulation_audit.py` and this report.

**Research references used:** The historical-only architecture contracts and the simulator's documented M5 quote-point adaptation of Chen, Chen and Jang (2025), arXiv:2506.11921. The independent examples verify the implemented mechanics and accounting.

**Implementation decisions and assumptions:** Midpoint crossings are signals, with fills occurring at the next eligible quote's ASK or BID. There is at most one pending intent at a time. Crossing several levels between observed quotes cannot prove intrabar order or multiple fills. Inventory uses average cost including purchase fees. Open holdings remain marked at final BID. Realized results include sale fees; final equity does not assume a forced terminal sale or charge a hypothetical exit fee. The supplied drawdown duration allocates observation-to-observation elapsed time using a left step.

| Test | Result |
| --- | --- |
| Independent hand-calculated partial sale | PASS. Two trades charged 4 in total fees; final cash was 996. Checked residual shares, allocated basis, two P&L components, equity, maximum drawdown and 300 seconds marked in drawdown. |
| Explicit gating with no eligible decisions | PASS after correction. Empty gated history and a decision available exactly at the terminal quote produce identical marks, intents and fills. An unrestricted baseline still buys. |
| Developer checks independently rerun | PASS. Eight tests cover balance preservation on reset, static stop, timing and disable handling, full cash reservation and extreme drawdown, malformed quotes, cadence gaps, and terminal intent handling. |
| Ruff on independent test module | PASS. |

**Failure severity and correction:** P0 causal ambiguity. The initial simulator treated an empty signal sequence as unrestricted. Merely appending a future decision changed earlier eligibility when the strategy had no eligible signal yet. Agent 06 corrected it in one cycle, with `None` as the unrestricted baseline and an explicit iterable as gated. The independent prefix regression passed. Experiment callers must use `None` for E1/E2; stale experiment artifacts created with empty lists must be regenerated. An initial hand example returned across the lower grid level earlier than expected. Adjusting its intervening quote isolated the intended later sale and the independent ledger then matched.

**Reproduction:** `python -m pytest -q tests/test_simulation.py tests/test_simulation_audit.py`. For the ledger example, divide buy notional 200 by ASK 89, divide sale notional 200 by BID 129, charge 2 on each, and allocate original basis 202 by fractional units sold.

**Recommended corrections and limitations:** Keep experiment baselines explicit. The quote-point fill assumption does not estimate queue priority, depth, slippage or simultaneous intrabar order. Calendar-sensitive annualization and a provider-verified OHLC release time remain unresolved at the source level. Interpret observation-based risk ratios within the configured historical simulation.

**Final status:** PASS for simulator and risk module after independent retest. Integrated experiment callers and results must satisfy their own validation gate.
