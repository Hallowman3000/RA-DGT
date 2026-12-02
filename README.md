# RA-DGT

Regime-Aware Dynamic Grid Trading is a historical research project. It asks whether hierarchical regime classification and information-driven sampling change simulated grid outcomes under matched assumptions.

This checkout includes source auditing, reproducible ingestion, sampling and regime models, historical simulation, and a research dashboard. The repository contains paired BID and ASK M5 OHLCV CSVs. Historical tick imbalance experiments E3 and E6 require timestamped raw events and are blocked with the current dataset.

## Reproduce the source audit

From the repository root, reproduce the published manifest with Python's standard library and Git. The audit records source hashes, provenance, observed coverage, cadence and quote alignment.

```sh
python scripts/audit_data.py --source-commit b0208cf45fbe6398ae54490f47a1f589a8f72569
```

See [data quality reports](reports/data_quality/) and [independent reviews](reports/agents/).

## Run local checks

Use Python 3.11 or 3.12. Create a virtual environment with `python -m venv .venv` and activate it with `source .venv/bin/activate` on Linux or `.venv\Scripts\Activate.ps1` in Windows PowerShell. Routine tests use lightweight inputs.

```sh
python -m pip install -r requirements-dev.txt -r requirements-research.txt
python -m pip install -e .
python -m pip check
python -m ruff check scripts src tests dashboard
python -m pytest --cov=scripts --cov=radgt --cov-report=term-missing
```

The [CI workflow](.github/workflows/research-checks.yml) includes Linux and Windows jobs.

See [architecture and roadmap](docs/), [research sources](references/), [agent responsibilities](agents/roles/README.md) and the [issue register](reports/failures/README.md).

## Materialize and run

```sh
python -m radgt.ingestion artifacts/market
python -m radgt.run --config configs/research.yaml --data artifacts/market --output artifacts/research
python -m streamlit run dashboard/app.py
```

Choose new output directories when repeating the materialization or pilot. The dashboard reads the default outputs above. Set `RADGT_MARKET` and `RADGT_RUN` to inspect alternate outputs. The run uses bounded chronological windows in the checked-in YAML config and exports test traces and a summary. Experimental metrics apply to this historical pilot.

The eight JSON exports supply instrument descriptors, schedule defaults and holidays. The CSVs remain the market source. Their timestamp labels are kept naive, with a provisional one-bar lag for close availability, and intervals spanning gaps do not generate returns. The JSONs do not document how the CSV exports encode times or volume. Historical tick imbalance experiments require event rows.

See the [historical pilot report](reports/experiments/historical-pilot.md) and [phase validation record](reports/agents/00-later-phases.md) for results, independent reviews and unresolved gates.
