"""Validate paired quote materialization using a tiny simulated Git checkout."""

import hashlib
import json
import subprocess
from datetime import datetime

import duckdb
import pytest

from radgt import ingestion

BID = "data/EURUSD_M5_BID_5years.csv"
ASK = "data/EURUSD_M5_ASK_5years.csv"
EXPORT = "data/exports/EUR-USD.json"
HEADER = "time,open,high,low,close,volume\n"
FIRST = "2024-02-01 00:00:00"
LATER = "2024-02-01 00:10:00"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()


@pytest.fixture
def tiny_source(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "--quiet")
    git(repo, "config", "core.autocrlf", "false")
    git(repo, "config", "user.name", "RA-DGT test")
    git(repo, "config", "user.email", "test@example.invalid")
    (repo / "data" / "exports").mkdir(parents=True)
    files = {
        BID: HEADER + f"{FIRST},10,12,8,11,0\n{LATER},11,12,9,11,2\n",
        ASK: HEADER + f"{FIRST},11,13,9,12,2\n{LATER},12,13,10,11,3\n",
        EXPORT: json.dumps(
            {
                "code": "EUR-USD",
                "defaultTimezone": "UTC",
                "tradeSchedule": "fixture",
                "priceScale": 1,
                "pipValue": 1,
                "histories": [{"period": "TICK"}],
            }
        ),
    }
    for name, contents in files.items():
        (repo / name).write_bytes(contents.encode("utf-8"))
    git(repo, "add", "data")
    git(repo, "commit", "--quiet", "-m", "Synthetic source fixture")
    source = git(repo, "rev-parse", "HEAD")
    manifest = {
        "source_git_commit": source,
        "timestamp_timezone": "unknown",
        "files": {
            path: {"sha256": hashlib.sha256(files[path].encode()).hexdigest()}
            for path in (BID, ASK)
        },
        "pairs": {"EURUSD": {"matched_timestamps": 2}},
    }
    reports = repo / "reports" / "data_quality"
    reports.mkdir(parents=True)
    (reports / "source_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(ingestion, "EXPORT_CODES", {"EURUSD": "EUR-USD"})
    return repo, source


def test_materialization_preserves_quote_sides_gaps_and_input_lineage(tmp_path, tiny_source):
    repo, source = tiny_source
    output = tmp_path / "market"
    manifest = ingestion.materialize(repo, output)
    assert manifest["source_git_commit"] == source
    assert manifest["export_metadata_git_commit"] == source
    assert manifest["timestamp_timezone"] is None
    assert not manifest["raw_tick_input_verified"]
    assert manifest["instruments"]["EURUSD"]["rows"] == 2
    parquet = output / "quotes.parquet"
    assert manifest["quotes_sha256"] == hashlib.sha256(parquet.read_bytes()).hexdigest()
    # The DuckDB catalog should still resolve after the published directory moves.
    relocated = tmp_path / "relocated"
    output.rename(relocated)
    with duckdb.connect(str(relocated / "market.duckdb"), read_only=True) as catalog:
        observed = catalog.execute(
            "SELECT time, open_spread, close_spread, bid_volume, ask_volume FROM quotes ORDER BY time"
        ).fetchall()
    assert observed == [
        (datetime.fromisoformat(FIRST), 1, 1, 0, 2),
        (datetime.fromisoformat(LATER), 1, 0, 2, 3),
    ]


def test_changed_source_tamper_leaves_no_published_derivative(tmp_path, tiny_source):
    repo, _ = tiny_source
    source = repo / BID
    with source.open("ab") as stream:
        stream.write(b"2024-02-01 00:15:00,10,12,8,11,0\n")
    output = tmp_path / "market"
    with pytest.raises(ValueError, match="recorded provenance"):
        ingestion.materialize(repo, output)
    assert not output.exists()


@pytest.mark.parametrize(
    ("ask_row", "diagnostic"),
    [
        ("2024-02-01 00:05:00,11,13,9,12,1", "1 BID-only keys, 1 ASK-only keys"),
        (f"{FIRST},9,13,8,12,1", "1 crossed open/close"),
        (f"{FIRST},11,13,9,12,NaN", "1 invalid"),
    ],
)
def test_pair_validation_rejects_misalignment_crosses_and_nonfinite_prices(
    tmp_path, ask_row, diagnostic
):
    bid, ask = tmp_path / "bid.csv", tmp_path / "ask.csv"
    bid.write_text(HEADER + f"{FIRST},10,12,8,11,0\n", encoding="utf-8")
    ask.write_text(HEADER + ask_row + "\n", encoding="utf-8")
    with duckdb.connect() as database:
        with pytest.raises(ValueError, match=diagnostic):
            ingestion.read_quotes(database, bid, ask)
