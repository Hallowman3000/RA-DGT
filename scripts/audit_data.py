"""Audit the canonical M5 CSV snapshot without writing to the data directory."""

import argparse
import csv
import hashlib
import json
import math
import re
import subprocess
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SYMBOLS = ("EURUSD", "GBPUSD", "USDCAD", "USDCHF", "USDJPY", "USOIL", "XAGUSD", "XAUUSD")
SIDES = ("BID", "ASK")
COLUMNS = ("time", "open", "high", "low", "close", "volume")
TIMESTAMP_FORMAT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}")
M5_SECONDS = 300


def git(*args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(ROOT), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def audit_csv(path: Path, source_commit: str) -> tuple[dict, dict, set, set]:
    relative = path.relative_to(ROOT).as_posix()
    expected_blob = git("rev-parse", "--verify", f"{source_commit}:{relative}")
    actual_blob = git("hash-object", "--no-filters", "--", relative)
    with path.open("rb") as source:
        sha256 = hashlib.file_digest(source, "sha256").hexdigest()

    quotes = {}
    seen_payloads = {}
    ambiguous = set()
    previous = None
    counts = Counter(
        {
            key: 0
            for key in (
                "rows",
                "bad_field_count",
                "bad_timestamps",
                "nonfinite_or_nonnumeric_rows",
                "nonpositive_price_rows",
                "negative_volume_rows",
                "zero_volume_rows",
                "invalid_ohlc_rows",
                "off_m5_grid_rows",
                "out_of_order_rows",
                "duplicate_timestamp_rows",
                "duplicate_record_rows",
            )
        }
    )
    with path.open(encoding="utf-8", newline="") as source:
        reader = csv.reader(source, strict=True)
        header = next(reader, [])
        if tuple(header) != COLUMNS:
            raise ValueError(f"{relative} has unexpected header {header!r}")
        for row in reader:
            counts["rows"] += 1
            if len(row) != len(COLUMNS):
                counts["bad_field_count"] += 1
                continue
            try:
                if TIMESTAMP_FORMAT.fullmatch(row[0]) is None:
                    raise ValueError("Unexpected timestamp format")
                timestamp = datetime.fromisoformat(row[0])
            except ValueError:
                counts["bad_timestamps"] += 1
                continue

            if timestamp.minute % 5 or timestamp.second:
                counts["off_m5_grid_rows"] += 1
            if previous is not None and timestamp < previous:
                counts["out_of_order_rows"] += 1
            previous = timestamp
            payload = tuple(row[1:])
            if timestamp in seen_payloads:
                counts["duplicate_timestamp_rows"] += 1
                ambiguous.add(timestamp)
                previous_payloads = seen_payloads[timestamp]
                if isinstance(previous_payloads, tuple):
                    previous_payloads = {previous_payloads}
                    seen_payloads[timestamp] = previous_payloads
                if payload in previous_payloads:
                    counts["duplicate_record_rows"] += 1
                previous_payloads.add(payload)
            else:
                seen_payloads[timestamp] = payload

            try:
                open_, high, low, close, volume = map(float, payload)
                if not all(map(math.isfinite, (open_, high, low, close, volume))):
                    raise ValueError("Non-finite numeric value")
            except ValueError:
                counts["nonfinite_or_nonnumeric_rows"] += 1
                continue
            nonpositive_price = min(open_, high, low, close) <= 0
            negative_volume = volume < 0
            invalid_ohlc = not (low <= min(open_, close) <= max(open_, close) <= high)
            counts["nonpositive_price_rows"] += nonpositive_price
            counts["negative_volume_rows"] += negative_volume
            counts["zero_volume_rows"] += volume == 0
            counts["invalid_ohlc_rows"] += invalid_ohlc
            if not (nonpositive_price or negative_volume or invalid_ohlc):
                quotes[timestamp] = (open_, close)

    times = sorted(seen_payloads)
    cadence = Counter(int((right - left).total_seconds()) for left, right in zip(times, times[1:]))
    grid_times = [time for time in times if time.minute % 5 == 0 and time.second == 0]
    gap_counts = Counter(
        int((right - left).total_seconds()) for left, right in zip(grid_times, grid_times[1:])
    )
    gaps = {delta: count for delta, count in gap_counts.items() if delta > M5_SECONDS}
    return (
        {
            "path": relative,
            "bytes": path.stat().st_size,
            "sha256": sha256,
            "source_git_blob": expected_blob,
            "matches_source_git_blob": actual_blob == expected_blob,
            "columns": header,
            "first_timestamp": times[0].isoformat(sep=" ") if times else None,
            "last_timestamp": times[-1].isoformat(sep=" ") if times else None,
            "unique_timestamps": len(times),
            "duplicate_timestamps": len(ambiguous),
            "mode_interval_seconds": min(cadence, key=lambda delta: (-cadence[delta], delta))
            if cadence
            else None,
            "five_minute_intervals": cadence[M5_SECONDS],
            "m5_grid_gaps": sum(gaps.values()),
            "unobserved_m5_grid_slots": sum(
                (delta // M5_SECONDS - 1) * count for delta, count in gaps.items()
            ),
            "max_m5_grid_gap_seconds": max(gaps, default=None),
            **counts,
        },
        quotes,
        set(times),
        ambiguous,
    )


def audit_pair(bid: tuple, ask: tuple) -> dict:
    _, bid_quotes, bid_timestamps, bid_ambiguous = bid
    _, ask_quotes, ask_timestamps, ask_ambiguous = ask
    shared_timestamps = bid_timestamps & ask_timestamps
    compared = (bid_quotes.keys() & ask_quotes.keys()) - bid_ambiguous - ask_ambiguous
    summary = {
        "matched_timestamps": len(shared_timestamps),
        "bid_only_timestamps": len(bid_timestamps - ask_timestamps),
        "ask_only_timestamps": len(ask_timestamps - bid_timestamps),
        "compared_valid_unambiguous_timestamps": len(compared),
        "matched_excluded_from_spread_analysis": len(shared_timestamps - compared),
    }
    for index, field in enumerate(("open", "close")):
        spreads = [ask_quotes[time][index] - bid_quotes[time][index] for time in sorted(compared)]
        summary[f"{field}_spread"] = {
            "negative": sum(value < 0 for value in spreads),
            "zero": sum(value == 0 for value in spreads),
            "min": min(spreads, default=None),
            "mean": math.fsum(spreads) / len(spreads) if spreads else None,
            "max": max(spreads, default=None),
        }
    return summary


def audit(source_commit: str) -> dict:
    names = {f"{symbol}_M5_{side}_5years.csv" for symbol in SYMBOLS for side in SIDES}
    found = {path.name for path in (ROOT / "data").glob("*.csv")}
    if names != found:
        missing = sorted(names - found)
        extra = sorted(found - names)
        raise ValueError(f"Unexpected source inventory, missing={missing}, extra={extra}")

    report = {
        "manifest_version": 1,
        "source_git_commit": source_commit,
        "timestamp_timezone": "unknown",
        "column_types": {
            "time": "naive datetime, YYYY-MM-DD HH:MM:SS",
            "open": "finite decimal text parsed as float",
            "high": "finite decimal text parsed as float",
            "low": "finite decimal text parsed as float",
            "close": "finite decimal text parsed as float",
            "volume": "finite decimal text parsed as float; unit undocumented",
        },
        "source_granularity": "aggregated M5 OHLC and volume quote-side bars",
        "files": {},
        "pairs": {},
    }
    for symbol in SYMBOLS:
        bid, ask = [
            audit_csv(ROOT / "data" / f"{symbol}_M5_{side}_5years.csv", source_commit)
            for side in SIDES
        ]
        report["files"].update({entry[0]["path"]: entry[0] for entry in (bid, ask)})
        report["pairs"][symbol] = audit_pair(bid, ask)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-commit", default="HEAD", help="Git commit containing the audited CSVs"
    )
    args = parser.parse_args()
    commit = git("rev-parse", "--verify", "--end-of-options", f"{args.source_commit}^{{commit}}")
    report = audit(commit)
    print(json.dumps(report, indent=2, allow_nan=False))
    if not all(file["matches_source_git_blob"] for file in report["files"].values()):
        parser.exit(1, "CSV bytes differ from the selected Git commit.\n")


if __name__ == "__main__":
    main()
