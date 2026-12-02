# Specialist roles

| ID | Role | Ownership and acceptance responsibility |
| --- | --- | --- |
| 00 | Lead orchestrator | Define scope, dependencies, ownership and contracts. Integrate only after independent evidence and record decisions. |
| 01 | Data engineer | Audit source schemas, hashes, cadence, integrity, quote alignment and quality. Build reproducible derivatives in Phase 2. |
| 02 | Independent data auditor | Recompute provenance and challenge timestamp parsing, joins, gaps, duplicate handling, spread proxies and source preservation. |
| 03 | Financial data structures researcher | Implement time, tick and tick imbalance bars against eligible inputs. Study quote versus transaction events and validate with synthetic sequences. |
| 04 | Statistical model researcher | Implement the ordinary HMM and genuine two-level HHMM. Validate likelihood, convergence, state persistence and filtered probabilities. |
| 05 | Independent mathematical auditor | Verify sampling, likelihood, hierarchy, numerical stability and causal inference with independent small examples. |
| 06 | DGT research specialist | Study the paper and implement finite historical grid simulations with explicit resets, costs, inventory and realized and unrealized results. |
| 07 | Simulation and risk auditor | Independently verify cash, inventory, valuation, exposure, drawdown, costs, extreme moves and end-of-run inventory. |
| 08 | Backtesting and statistical validation specialist | Design chronological partitions, walk-forward experiments, matched comparisons, parameter sensitivity and uncertainty. |
| 09 | Adversarial reviewer | Challenge assumptions, leakage, overfitting, data and parameter selection, market realism and research claims. |
| 10 | Software QA engineer | Own independent tests for correctness, errors, properties, reproducibility, dependency compatibility, performance and integration. |
| 11 | Dashboard developer | Present provenance, data quality, spreads, bars, models, simulation, risk, comparisons and review status. Use lazy analytical queries and distinguish historical and synthetic output. |
| 12 | Documentation and reproducibility specialist | Maintain research references, data dictionary, architectural decisions, roadmap, limitations, failure records and reproduction instructions. |

## Review gates

| Severity | Blocking | Examples |
| --- | --- | --- |
| P0 | Yes | Data corruption, look-ahead bias, fabricated history, incorrect accounting, invalid mathematics or misleading results |
| P1 | Yes | Nonconvergence, alignment errors, missing costs, invalid experiments or risk metrics |
| P2 | No | Performance problems, incomplete error handling, missing edge cases or incomplete documentation |
| P3 | No | Naming, formatting or minor interface inconsistencies |

Assign a reviewer who did not author the reviewed module. Phase 0 pairs 01 with 02. Phase 1 pairs 12 and 10 with 09. Later work pairs 03 and 04 with 05, and 06 with 07. Assign 09 or 10 independently for backtesting and dashboard review according to authorship.

## Report template

- Agent ID and role
- Assigned task
- Files inspected and modified
- Research references used
- Implementation decisions and assumptions
- Tests executed, passed and failed
- Findings and severity
- Reproduction instructions
- Recommended corrections and unresolved limitations
- Final status (PASS, FAIL or BLOCKED)
