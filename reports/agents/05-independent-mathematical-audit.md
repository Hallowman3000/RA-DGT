# Agent 05 · Independent mathematical auditor

**Assigned task** — Independently review financial sampling, midpoint features, the ordinary HMM, and the two-level HHMM.

**Files inspected** — `src/radgt/bars.py`, `src/radgt/features.py`, `src/radgt/models.py`, `docs/architecture.md`, and `references/README.md`.

**Files modified** — `tests/test_model_audit.py` and this report. The module authors own and corrected implementation code.

**Research references used** — The hierarchical emission and filtering requirements documented from Oelschläger and Adam and the tick-rule and TIB conventions in the project's research reference notes. Checks use independently calculated probabilities and synthetic sequences.

**Implementation decisions and assumptions** — Enumerate every latent path on very short sequences and compute Gaussian densities directly. Compare ordinary and nested likelihoods and posterior probabilities at every prefix, including a missing coarse observation and one admitted only at block end. Test variable block lengths, deterministic transitions, fine chains conditional on coarse state, and training recovery without assuming state label order. Check a hand-calculated TIB sequence across a bar boundary with equal prices. Verify that prefix features and latent probabilities stay fixed when subsequent observations change.

**Tests executed and passed** — Twelve independent pytest cases passed. They cover sampling and timing boundaries, aggregated-input rejection, probabilistic normalization including underflow cases, convergence and synthetic ordinary and hierarchical recovery, and separation of filtered probabilities from retrospective decoding.

**Tests failed** — No failed cases in the final targeted run.

**Failure severity and corrections** — Two P2 input and annotation findings were sent to the model author. Explicit floating-point NaN coarse input is now rejected and failed restarts carry an optional likelihood type. Follow-up tests verified the corrected coarse validation and numerically extreme normalized posteriors. No P0 or P1 model/sampling findings remain in this audit's scope.

**Reproduction**

```sh
python -m pytest -q tests/test_model_audit.py
```

**Recommended corrections** — Recheck package compatibility as dependencies evolve. The initial run with NumPy 2.5 emitted a hmmlearn deprecation warning from an upstream shape assignment.

**Unresolved limitations** — Synthetic regime recovery checks distinguishable distributions. They do not establish empirical regime validity, full initialization robustness, or historical tick-sampling results. Historical TIB remains blocked.

**Final status** — PASS for independent mathematical and software validation.
