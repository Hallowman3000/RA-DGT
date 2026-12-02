# Frozen M5 historical pilot

The checked-in configuration covers eight instruments, two chronological folds, and separate validation and test windows. Feature parameters, costs, confidence threshold and optimizer budget were held fixed across each eligible comparison. The runtime records implementation and config hashes, source and metadata commits, library versions and the ingested Parquet hash.

| Experiment | Converged test supports | Observed comparison |
| --- | ---: | --- |
| E1 static grid | 16/16 | Baseline under the stated cash-only starting condition. |
| E2 dynamic grid | 16/16 | All 16 nominal paired 95% intervals against E1 included zero. |
| E3 TIB with DGT | BLOCKED | Historical event rows unavailable. |
| E4 HMM with DGT | 16/16 | Fifteen of 16 nominal paired intervals against E2 included zero. The one positive interval occurred in the earlier pilot fold. Absolute window returns were negative in all 16. |
| E5 HHMM with DGT | 0/16 | Both restarts reached the 80-iteration limit for every fit. No portfolio outcomes were produced. |
| E6 TIB with HHMM and DGT | BLOCKED | Historical event rows unavailable. |

The comparisons estimate paired differences in mean observed equity returns using a moving-block bootstrap. The intervals are per instrument and fold and have no multiple-comparison adjustment. The final 2025 test fold produced no interval excluding zero for either eligible comparison. These windows do not establish an improvement from changing the reset rule or adding the baseline regime gate. The hierarchy and historical sampling hypotheses remain unanswered.

The HMM gate uses posterior confidence without giving the state indices an economic direction. Latent transitions are in retained observation order for HMM and retained block order for HHMM. Returns across missing bars are excluded from the features. A quote gap cancels unresolved intents. The same quote stream drives every simulation on a given window. Each fold starts with cash and marks remaining long inventory at the final BID. The higher transaction-cost setting is a sensitivity check and uses the same quotes and model outputs.

The canonical and instrument catalogs identify no underlying order-book sequence. Close availability uses the provisional source-label-plus-five-minutes convention. No annual return or Calmar estimate is published because the calendar and timestamp provenance needed for a comparable annualization are unverified. Sharpe, Sortino and volatility use observed returns without annual scaling. Quote spreads are built into BID/ASK fills and fees are charged separately.

## Reproduce

From the repository root in the documented virtual environment:

```sh
python -m radgt.ingestion artifacts/market
python -m radgt.run --workers 4
```

Use different output paths when the defaults already exist. Read `artifacts/research/summary.json` for window-level metrics, nonconvergence diagnostics, and the fee sensitivity results. Test traces are listed by fold, instrument and experiment under the same output directory.

## Separate 2026 follow-up

A training-only diagnostic on the earlier EURUSD fold converged after 235 and 243 iterations with a budget of 600. The follow-up used that budget on a previously unrun February 2026 holdout. Market inputs, policy and threshold, costs, random seed, and split widths were held fixed. The earlier pilot failures remain part of the record.

All eight follow-up HHMM fits converged, with selected restart counts from 83 to 230 iterations. E1, E2, E4 and E5 completed on the eight matched test supports. Every nominal 95% paired interval for E5 minus E2 included zero. Seven of eight E5 minus E4 intervals included zero, with one single-instrument positive interval before multiplicity adjustment. E5 simulated window returns ranged from −0.831% to +0.639%. The doubled fee reduced E5's window return for every instrument. This single extra fold gives no consistent evidence that HHMM improves simulated outcomes. The XAGUSD static-grid result was an outlier (+18.809%) in the follow-up. Review results by instrument and fold because a pooled mean can be dominated by that observation.

The repeated frozen run took 51.7 seconds with 272.8 MiB peak resident memory for a single worker. The 2026 follow-up took 37.8 seconds with 274.2 MiB for a single worker. Both used four workers. Reported memory is a per-worker maximum, and timing reflects the local Linux environment.

```sh
python -m radgt.run --config configs/followup-2026.yaml --output artifacts/research-followup-2026 --workers 4
```

The detailed follow-up report is in `artifacts/research-followup-2026/summary.json`. Point `RADGT_RUN` at that directory before starting Streamlit to inspect its historical HHMM traces.
