# Agent 04 — Statistical model research

**Final status: PASS for model implementation and synthetic developer checks.**

- **Assignment** — Implement the ordinary Gaussian HMM and two-level Gaussian HHMM, with fit diagnostics, causal filtering, likelihood scoring and retrospective decoding.
- **Files inspected** — `docs/architecture.md`, `references/README.md`, `requirements-research.txt` and the supplied HHMM article, especially §§2.1–2.3.
- **Files modified** — `src/radgt/models.py` and this report.
- **Reference** — Oelschläger and Adam (2020), *Detecting bearish and bullish markets in financial time series using hierarchical hidden Markov models*, arXiv v1.
- **Implementation** — The ordinary model estimates Gaussian parameters with hmmlearn. The HHMM jointly estimates a coarse transition and state-specific fine transition, initial and emission parameters with nested EM. A completed block carries one coarse posterior to the next block. The inner distribution starts anew in each block conditional on its coarse state. The paper formulation multiplies the fine-block likelihood and a separate coarse density. The M5 adaptation omits the coarse density to avoid multiplying in a deterministic aggregate of the same fine data. A caller can supply an optional coarse observation at block completion. The prefix filter marginalizes that observation until supplied. Viterbi decoding is retrospective and has a separate method.
- **Assumptions** — Inputs are one-dimensional and finite. Block construction and availability are the caller's responsibility. State indices are arbitrary, and no inferred economic label follows from their order. The ordinary chain takes one transition per admitted observation, and the coarse chain takes one per block. Neither applies an elapsed-time transition across gaps. Gaussian distributions and the conditional independence of separate coarse and fine observations are modeling assumptions.

## Developer checks

Ruff passed. The following checks passed with Python 3.12.14 on Linux.

| Check | Result |
| --- | --- |
| Normalize ordinary and joint posteriors and compare fitted diagnostics with direct likelihood scoring | Passed for ordinary, fine-only and two-factor models |
| Identical state densities at observation size 10^150 under deterministic transitions | Ordinary and HHMM inference retained nonuniform prior mass, and decoding selected the more probable state |
| Causal HHMM prefix | The first 11 posterior rows matched a separate run restricted to those 11 events |
| Parameter count | Ordinary 7, fine-only HHMM 17, two-factor HHMM 21 for two states per level |
| Explicit missing coarse observation validation | NaN rejected, with missing values represented by `None` |
| Synthetic Gaussian volatility-regime recovery | Fine-only coarse-state assignments matched all 90 complete blocks after possible label reversal. All selected estimators converged on this fixture |

There were no failed developer checks in the final run. Before the final run, import ordering and explicit missing coarse validation were corrected. No P0 or P1 developer finding remains. Monitor restart diagnostics and conservatively reject nonconverged historical fits. AIC and BIC should only compare matched observation targets. The two-factor values describe a joint target distinct from the fine-only target.

## Reproduction

Run `python -m ruff check src/radgt/models.py` and the independent model cases under `tests/`. To reconstruct the developer fit fixture, create a NumPy generator with seed 123 and coarse states `np.repeat([0, 1, 0, 1, 0, 1], 15)`. Create a 36-observation block per state from a centered Gaussian with scale 0.5 or 2, respectively. Fit the HMM on the concatenated sequence with two restarts, a limit of 60 iterations and tolerance 0.02. Fit the fine-only HHMM with two restarts, a limit of 100 iterations and the same tolerance. For the two-factor comparison, draw one independent Gaussian observation per block centered on its generating coarse state with scale 0.25 from the same generator, then fit with two restarts, a limit of 60 iterations and tolerance 0.02. Compare fitted likelihood to direct scoring, and evaluate coarse recovery at block ends under both label permutations.

## Unresolved limitations

This report validates synthetic behavior only. Historical convergence and generalization require chronological experiments and independent checks. Multi-restart optimization does not guarantee a global maximum. Fit diagnostics record near-convergence and failed restarts. Event-time transitions and Gaussian densities can be inadequate for historical returns. The optional separate coarse density must be omitted where independent evidence is unavailable. Agent 05 owns independent numerical review.
