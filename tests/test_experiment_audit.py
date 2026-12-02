"""Exercise chronological orchestration with tiny synthetic quote fixtures."""

from dataclasses import dataclass
from datetime import datetime, timedelta

import duckdb
import numpy as np
import pandas as pd
import pytest

from radgt import experiment


@dataclass
class Diagnostics:
    converged: bool = True


class FitFixture:
    def __init__(self, hierarchical):
        self.diagnostics = Diagnostics()
        self.hierarchical = hierarchical

    def filter(self, values):
        if self.hierarchical:
            self.coarse = np.tile([0.75, 0.25], (sum(map(len, values)), 1))
            return self
        return np.tile([0.75, 0.25], (len(values), 1))


def test_fold_reuses_frozen_training_for_models_and_emits_both_out_of_sample_traces(
    tmp_path, monkeypatch
):
    trained = {}
    start = datetime(2024, 1, 2)
    cadence = timedelta(minutes=5)
    rows = [(start + cadence * index, 100 + index, 102 + index) for index in range(40)]
    config = {
        "train_bars": 40,
        "block_size": 2,
        "seed": 1,
        "restarts": 1,
        "max_iter": 5,
        "initial_cash": 1000,
        "step": 0.01,
        "levels": 2,
        "order_fraction": 0.1,
        "fee_rate": 0.0002,
        "fee_sensitivity": 0.0004,
        "confidence": 0.7,
    }

    def train_hmm(values, **options):
        trained["E4"] = values
        return FitFixture(False)

    def train_hhmm(values, **options):
        trained["E5"] = np.concatenate(values)
        return FitFixture(True)

    monkeypatch.setattr(experiment, "fit_hmm", train_hmm)
    monkeypatch.setattr(experiment, "fit_hhmm", train_hhmm)
    bounds = ("toy", start + cadence * 10, start + cadence * 20, start + cadence * 40)
    with duckdb.connect() as database:
        database.execute(
            "CREATE TABLE quotes (symbol VARCHAR, time TIMESTAMP, bid_close DOUBLE, ask_close DOUBLE)"
        )
        database.executemany(
            "INSERT INTO quotes VALUES (?, ?, ?, ?)", [("TEST", *row) for row in rows]
        )
        results = experiment.run_fold(database, "TEST", bounds, config, tmp_path)

    np.testing.assert_allclose(trained["E4"], np.diff(np.log(np.arange(101, 110))))
    np.testing.assert_array_equal(trained["E4"], trained["E5"])
    assert {(row["split"], row["experiment"], row["status"]) for row in results} == {
        (split, name, "PASS")
        for split in ("validation", "test")
        for name in ("E1", "E2", "E4", "E5")
    }
    for name in ("E4", "E5"):
        trace = pd.read_parquet(tmp_path / "toy" / "TEST" / name / "filtered.parquet")
        assert len(trace) == 18
        assert (trace["available_at"] > bounds[2]).all()
        assert (trace["available_at"] < bounds[3]).all()
        np.testing.assert_allclose(trace[["state_0", "state_1"]].sum(axis=1), 1)


def test_partitions_reject_overlapping_held_out_windows_and_duplicate_fold_ids():
    good = {
        "id": "a",
        "train_end": "2024-01-01",
        "test_start": "2024-02-01",
        "test_end": "2024-03-01",
    }
    overlapping = good | {"id": "b", "test_start": "2024-02-28", "test_end": "2024-04-01"}
    duplicate = good | {"test_start": "2024-03-01", "test_end": "2024-04-01"}
    with pytest.raises(ValueError, match="chronological"):
        list(experiment.partitions([good, overlapping]))
    with pytest.raises(ValueError, match="unique"):
        list(experiment.partitions([good, duplicate]))


def test_paired_bootstrap_reproduces_constant_differences_and_is_seed_stable():
    base = np.full(31, 100)
    candidate = 100 * np.cumprod(np.repeat(1.002, 31))
    result = experiment.paired_uncertainty(base, candidate, 82, block=10, replicates=50)
    assert result["mean_return_delta"] == pytest.approx(0.002)
    assert result["ci95"] == pytest.approx([0.002, 0.002])
    assert result == experiment.paired_uncertainty(base, candidate, 82, block=10, replicates=50)


def test_real_models_combine_with_the_simulator_in_a_small_synthetic_research_fold(tmp_path):
    rng = np.random.default_rng(303)
    cadence = timedelta(minutes=5)
    start = datetime(2024, 1, 2)
    # Use persistent, distinguishable simulated log-return regimes to exercise both fitters.
    latent = np.repeat([-1, 1, -1, 1], 40)
    returns = rng.normal(latent * 0.015, 0.002)
    mids = 100 * np.exp(np.r_[0, np.cumsum(returns)])
    config = {
        "train_bars": 161,
        "block_size": 4,
        "seed": 47,
        "restarts": 2,
        "max_iter": 50,
        "initial_cash": 1000,
        "step": 0.02,
        "levels": 2,
        "order_fraction": 0.1,
        "fee_rate": 0.0002,
        "fee_sensitivity": 0.0004,
        "confidence": 0.7,
    }
    rows = [
        ("SYNTH", start + cadence * index, mid - 0.03, mid + 0.03) for index, mid in enumerate(mids)
    ]
    bounds = ("synthetic", start + cadence * 120, start + cadence * 140, start + cadence * 161)
    with duckdb.connect() as database:
        database.execute(
            "CREATE TABLE quotes (symbol VARCHAR, time TIMESTAMP, bid_close DOUBLE, ask_close DOUBLE)"
        )
        database.executemany("INSERT INTO quotes VALUES (?, ?, ?, ?)", rows)
        outcomes = experiment.run_fold(database, "SYNTH", bounds, config, tmp_path)
    tested = {row["experiment"]: row for row in outcomes if row["split"] == "test"}
    assert tested["E1"]["status"] == tested["E2"]["status"] == "PASS"
    assert tested["E4"]["status"] == tested["E5"]["status"] == "PASS"
    for name in ("E4", "E5"):
        assert tested[name]["model"]["converged"]
        assert np.isfinite(tested[name]["model"]["log_likelihood"])
        assert (tmp_path / "synthetic" / "SYNTH" / name / "filtered.parquet").is_file()
