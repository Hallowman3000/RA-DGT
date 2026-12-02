"""Independent synthetic checks for the Phase 0 data audit."""

import hashlib
import json
import subprocess
import sys
from datetime import datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from scripts import audit_data

HEADER = "time,open,high,low,close,volume\n"
BID_PATH = "data/EURUSD_M5_BID_5years.csv"
ASK_PATH = "data/EURUSD_M5_ASK_5years.csv"

BID_ROWS = """2024-01-02 00:00:00,10,12,9,11,2
2024-01-02 00:05:00,10,12,9,11,2
2024-01-02 00:05:00,10,12,9,11,2
2024-01-02 00:15:00,11,13,10,12,3
2024-01-02 00:20:00,11,13,10,NaN,3
2024-01-02 00:25:00,11,10,9,12,3
2024-01-02 00:30:00,11,13,10,12,-1
2024-01-02 00:35:00,0,13,0,12,3
2024-01-02 00:41:00,11,13,10,12,0
2024-01-02 00:40:00+00:00,11,13,10,12,3
2024-01-02 00:10:00,11,13,10,12
2024-01-02 00:40:00,11,13,10,12,3
"""

ASK_ROWS = """2024-01-02 00:00:00,11,13,10,12,2
2024-01-02 00:05:00,11,13,10,12,2
2024-01-02 00:10:00,11,13,10,12,2
2024-01-02 00:15:00,10,13,9,12,3
2024-01-02 00:20:00,11,13,10,12,3
"""


def git(root, *args):
    result = subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


@pytest.fixture
def source_repo(tmp_path, monkeypatch):
    git(tmp_path, "init", "--quiet")
    git(tmp_path, "config", "core.autocrlf", "false")
    git(tmp_path, "config", "user.name", "RA-DGT test")
    git(tmp_path, "config", "user.email", "test@example.invalid")
    for relative, rows in [(BID_PATH, BID_ROWS), (ASK_PATH, ASK_ROWS)]:
        path = tmp_path / relative
        path.parent.mkdir(exist_ok=True)
        path.write_bytes((HEADER + rows).encode("utf-8"))
    git(tmp_path, "add", "data")
    git(tmp_path, "commit", "--quiet", "-m", "Synthetic CSV fixture")
    monkeypatch.setattr(audit_data, "ROOT", tmp_path)
    monkeypatch.setattr(audit_data, "SYMBOLS", ("EURUSD",))
    return tmp_path, git(tmp_path, "rev-parse", "HEAD")


def test_source_audit_identifies_integrity_and_quality_findings(source_repo):
    root, commit = source_repo
    report = audit_data.audit(commit)
    bid = report["files"][BID_PATH]
    assert report["timestamp_timezone"] == "unknown"
    assert report["source_git_commit"] == commit
    assert bid["matches_source_git_blob"]
    assert bid["sha256"] == hashlib.sha256((HEADER + BID_ROWS).encode()).hexdigest()
    expected_counts = {
        "rows": 12,
        "bad_field_count": 1,
        "bad_timestamps": 1,
        "nonfinite_or_nonnumeric_rows": 1,
        "nonpositive_price_rows": 1,
        "negative_volume_rows": 1,
        "zero_volume_rows": 1,
        "invalid_ohlc_rows": 1,
        "off_m5_grid_rows": 1,
        "out_of_order_rows": 1,
        "duplicate_timestamp_rows": 1,
        "duplicate_record_rows": 1,
        "m5_grid_gaps": 1,
        "unobserved_m5_grid_slots": 1,
        "mode_interval_seconds": 300,
        "first_timestamp": "2024-01-02 00:00:00",
        "last_timestamp": "2024-01-02 00:41:00",
    }
    assert {key: bid[key] for key in expected_counts} == expected_counts
    pair = report["pairs"]["EURUSD"]
    assert pair["matched_timestamps"] == 4
    assert pair["bid_only_timestamps"] == 5
    assert pair["ask_only_timestamps"] == 1
    assert pair["compared_valid_unambiguous_timestamps"] == 2
    assert pair["matched_excluded_from_spread_analysis"] == 2
    assert pair["open_spread"] == {"negative": 1, "zero": 0, "min": -1, "mean": 0, "max": 1}
    assert pair["close_spread"]["zero"] == 1
    assert git(root, "status", "--porcelain") == ""


def test_cli_fails_when_source_bytes_differ(source_repo, monkeypatch, capsys):
    root, commit = source_repo
    monkeypatch.setattr(sys, "argv", ["audit_data.py", "--source-commit", commit])
    path = root / ASK_PATH
    with path.open("ab") as output:
        output.write(b"2024-01-02 00:25:00,11,13,10,12,3\n")
    with pytest.raises(SystemExit) as error:
        audit_data.main()
    captured = capsys.readouterr()
    assert error.value.code == 1
    assert not json.loads(captured.out)["files"][ASK_PATH]["matches_source_git_blob"]
    assert path.read_bytes().endswith(b"2024-01-02 00:25:00,11,13,10,12,3\n")


@pytest.mark.parametrize("invalid", ["inventory", "header"])
def test_unexpected_source_structure_is_rejected(source_repo, invalid):
    root, commit = source_repo
    if invalid == "inventory":
        (root / ASK_PATH).unlink()
        message = "Unexpected source inventory"
    else:
        (root / ASK_PATH).write_bytes(b"wrong,columns\n")
        message = "unexpected header"
    with pytest.raises(ValueError, match=message):
        audit_data.audit(commit)


@given(st.lists(st.integers(min_value=-10, max_value=10), min_size=0, max_size=20))
def test_spread_uses_ask_minus_bid_and_excludes_unpaired_timestamps(offsets):
    start = datetime(2024, 1, 2)
    stamps = [start + timedelta(minutes=5 * index) for index in range(len(offsets))]
    bid_quotes = dict.fromkeys(stamps, (100, 100))
    bid_quotes[start - timedelta(minutes=5)] = (10000, 10000)
    ask_quotes = {stamp: (100 + offset, 100 + offset) for stamp, offset in zip(stamps, offsets)}
    report = audit_data.audit_pair(
        ({}, bid_quotes, set(bid_quotes), set()),
        ({}, ask_quotes, set(ask_quotes), set()),
    )
    assert report["bid_only_timestamps"] == 1
    assert report["ask_only_timestamps"] == 0
    assert report["matched_timestamps"] == len(offsets)
    expected = {
        "negative": sum(offset < 0 for offset in offsets),
        "zero": offsets.count(0),
        "min": min(offsets, default=None),
        "mean": sum(offsets) / len(offsets) if offsets else None,
        "max": max(offsets, default=None),
    }
    assert report["open_spread"] == report["close_spread"] == expected
