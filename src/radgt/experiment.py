"""Chronological research orchestration for the frozen M5 experiment configuration."""

from dataclasses import asdict
from datetime import datetime, timedelta
from time import perf_counter

import duckdb
import numpy as np

from radgt.features import CloseBar, build_feature_blocks, build_features
from radgt.models import fit_hhmm, fit_hmm
from radgt.risk import evaluate
from radgt.simulation import Decision, GridConfig, Quote, simulate

BAR = timedelta(minutes=5)
MODEL_EXPERIMENTS = {"E4": "HMM", "E5": "HHMM"}
BLOCKED = {
    key: "Historical event-level inputs are unavailable for tick imbalance sampling."
    for key in ("E3", "E6")
}


def partitions(folds):
    """Return chronological half-open boundaries and reject overlapping test windows."""
    previous_end = None
    seen = set()
    for fold in folds:
        train_end, start, end = (
            datetime.fromisoformat(fold[key]) for key in ("train_end", "test_start", "test_end")
        )
        if not train_end < start < end or (previous_end is not None and start < previous_end):
            raise ValueError(f"Invalid chronological boundaries in {fold['id']}")
        if fold["id"] in seen:
            raise ValueError("Fold IDs must be unique")
        seen.add(fold["id"])
        previous_end = end
        yield fold["id"], train_end, start, end


def query_quotes(database, symbol, start, end, train_bars=None):
    sql = """
        SELECT time, bid_close, ask_close FROM quotes
        WHERE symbol = ? AND time < ?
    """
    params = [symbol, end]
    if start is not None:
        sql += " AND time >= ?"
        params.append(start)
    if train_bars is not None:
        sql += " ORDER BY time DESC LIMIT ?"
        params.append(train_bars)
    else:
        sql += " ORDER BY time"
    rows = database.execute(sql, params).fetchall()
    return list(reversed(rows)) if train_bars is not None else rows


def features(symbol, quotes, cutoff, size, complete):
    rows = build_features(symbol, (CloseBar(*row) for row in quotes), size)
    selected = tuple(row for row in rows if row.available_at < cutoff)
    return tuple(build_feature_blocks(selected, block_size=size, complete_only=complete))


def paired_uncertainty(baseline, candidate, seed, block=24, replicates=400):
    """Paired moving-block bootstrap of mean equity-return differences."""
    baseline, candidate = np.asarray(baseline), np.asarray(candidate)
    if baseline.shape != candidate.shape or len(baseline) <= block:
        return None
    differences = candidate[1:] / candidate[:-1] - baseline[1:] / baseline[:-1]
    rng = np.random.default_rng(seed)
    width = len(differences)
    starts = rng.integers(0, width - block + 1, (replicates, (width + block - 1) // block))
    indexes = (starts[..., None] + np.arange(block)).reshape(replicates, -1)[:, :width]
    return {
        "mean_return_delta": float(np.mean(differences)),
        "ci95": np.quantile(differences[indexes].mean(axis=1), [0.025, 0.975]).tolist(),
        "block_bars": block,
        "replicates": replicates,
    }


def connect_artifacts(path):
    database = duckdb.connect(config={"threads": 1})
    parquet = str((path / "quotes.parquet").resolve()).replace("'", "''")
    database.execute(f"CREATE VIEW quotes AS SELECT * FROM read_parquet('{parquet}')")
    return database


def _equity(result):
    return [mark.equity for mark in result.marks]


def _grid(config, dynamic, fee_rate):
    settings = {key: config[key] for key in ("initial_cash", "step", "levels", "order_fraction")}
    return GridConfig(**settings, dynamic=dynamic, fee_rate=fee_rate)


def _model_decisions(blocks, model, experiment, confidence):
    values = [np.array([row.log_return for row in block]) for block in blocks]
    if experiment == "E4":
        probabilities = model.filter(np.concatenate(values))
    else:
        probabilities = model.filter(values).coarse
    # Use confidence in the training-state identity, without interpreting indices as bull/bear.
    decisions = [
        Decision(row.available_at, bool(max(probability) >= confidence))
        for row, probability in zip(
            (row for group in blocks for row in group), probabilities, strict=True
        )
    ]
    return decisions, probabilities


def _simulate(rows, config, decisions=None, *, dynamic=True, fee_rate=None):
    return simulate(
        [Quote(time + BAR, bid, ask) for time, bid, ask in rows],
        _grid(config, dynamic, config["fee_rate"] if fee_rate is None else fee_rate),
        decisions,
    )


def _metrics(result):
    # Annualization is deliberately omitted while the source trading calendar is unverified.
    metrics = evaluate(result, periods_per_year=1)
    metrics["observation_volatility"] = metrics.pop("annualized_volatility")
    metrics["annualized_return"] = None
    metrics["calmar"] = None
    drawdown = metrics["max_drawdown"]
    metrics["window_return_to_drawdown"] = metrics["total_return"] / drawdown if drawdown else None
    return metrics


def run_fold(database, symbol, bounds, config, output):
    fold, train_end, start, end = bounds
    training = query_quotes(database, symbol, None, train_end, config["train_bars"])
    training_blocks = features(symbol, training, train_end, config["block_size"], True)
    if not training_blocks:
        raise ValueError(f"No complete training blocks for {fold}/{symbol}")
    models, errors, timings = {}, {}, {}
    for experiment in MODEL_EXPERIMENTS:
        started = perf_counter()
        try:
            blocks = [np.array([row.log_return for row in block]) for block in training_blocks]
            options = {key: config[key] for key in ("seed", "restarts", "max_iter")}
            models[experiment] = (
                fit_hmm(np.concatenate(blocks), **options)
                if experiment == "E4"
                else fit_hhmm(blocks, **options)
            )
            if not models[experiment].diagnostics.converged:
                errors[experiment] = {
                    "status": "FAIL",
                    "error": "No restart converged",
                    "model": asdict(models.pop(experiment).diagnostics),
                }
        except (ValueError, RuntimeError, FloatingPointError) as exc:
            errors[experiment] = {"status": "FAIL", "error": str(exc)}
        finally:
            timings[experiment] = perf_counter() - started

    summaries = []
    for split, lower, upper in (("validation", train_end, start), ("test", start, end)):
        source = query_quotes(database, symbol, lower, upper)
        source = [row for row in source if row[0] + BAR < upper]
        if len(source) < 2:
            raise ValueError(f"Insufficient {split} observations for {fold}/{symbol}")
        blocks = features(symbol, source, upper, config["block_size"], False)
        results = {}
        for experiment in ("E1", "E2", *MODEL_EXPERIMENTS):
            entry = {"fold": fold, "symbol": symbol, "split": split, "experiment": experiment}
            if experiment in errors:
                summaries.append(entry | errors[experiment])
                continue
            model = models.get(experiment)
            decisions, probabilities = None, ()
            if model:
                if not blocks:
                    summaries.append(
                        entry | {"status": "FAIL", "error": "No causal features in split"}
                    )
                    continue
                decisions, probabilities = _model_decisions(
                    blocks, model, experiment, config["confidence"]
                )
                decisions.insert(0, Decision(source[0][0], False))
            started = perf_counter()
            base = _simulate(source, config, decisions, dynamic=experiment != "E1")
            sensitivity = _simulate(
                source,
                config,
                decisions,
                dynamic=experiment != "E1",
                fee_rate=config["fee_sensitivity"],
            )
            comparison = "E1" if experiment == "E2" else "E2"
            uncertainty = (
                paired_uncertainty(_equity(results[comparison]), _equity(base), config["seed"])
                if comparison in results
                else None
            )
            hmm_comparison = (
                paired_uncertainty(_equity(results["E4"]), _equity(base), config["seed"])
                if experiment == "E5" and "E4" in results
                else None
            )
            results[experiment] = base
            details = {
                **entry,
                "status": "PASS",
                "risk": _metrics(base),
                "higher_cost_risk": _metrics(sensitivity),
                "paired_uncertainty": uncertainty,
                "paired_vs_hmm": hmm_comparison,
                "compared_with": comparison if uncertainty else None,
                "evaluation_quotes": len(source),
                "training_features": sum(map(len, training_blocks)),
                "evaluation_features": sum(map(len, blocks)),
                "simulation_seconds": perf_counter() - started,
            }
            if model:
                details["fit_seconds"] = timings[experiment]
                details["model"] = asdict(model.diagnostics)
            summaries.append(details)
            if split == "test":
                write_trace(output, fold, symbol, experiment, base, blocks, probabilities)
    return summaries


def write_trace(output, fold, symbol, experiment, result, blocks, probabilities):
    import pandas as pd

    path = output / fold / symbol / experiment
    path.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([asdict(mark) for mark in result.marks]).to_parquet(
        path / "marks.parquet", index=False
    )
    for name in ("fills", "intents", "resets"):
        records = getattr(result, name)
        if records:
            pd.DataFrame([asdict(record) for record in records]).to_parquet(
                path / f"{name}.parquet",
                index=False,
            )
    if len(probabilities):
        times = [row.available_at for block in blocks for row in block]
        table = pd.DataFrame(probabilities).add_prefix("state_")
        table.insert(0, "available_at", times)
        table.to_parquet(path / "filtered.parquet", index=False)
