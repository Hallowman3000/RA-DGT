"""Run the offline historical pilot against validated local derivatives."""

import argparse
import hashlib
import importlib.metadata
import json
import re
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import repeat
from pathlib import Path
from time import perf_counter

import yaml

from radgt.experiment import BLOCKED, connect_artifacts, partitions, run_fold


def peak_memory():
    try:
        import resource
    except ImportError:
        return None
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


def run_job(task, data, output, config):
    fold, symbol = task
    with connect_artifacts(data) as database:
        results = run_fold(database, symbol, fold, config, output)
    print(f"Completed {fold[0]}/{symbol}", flush=True)
    return results, peak_memory()


def verify_market(directory):
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if (
        manifest.get("version") != 2
        or manifest.get("source_granularity") != "M5 quote-side OHLCV"
        or manifest.get("raw_tick_input_verified") is not False
        or not all(
            re.fullmatch(r"[0-9a-f]{40}", str(manifest.get(key)))
            for key in ("source_git_commit", "export_metadata_git_commit")
        )
    ):
        raise ValueError("Unsupported market manifest. Rebuild the audited M5 derivatives.")
    with (directory / "quotes.parquet").open("rb") as source:
        actual = hashlib.file_digest(source, "sha256").hexdigest()
    if manifest.get("quotes_sha256") != actual:
        raise ValueError("Parquet bytes differ from the generated manifest.")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/research.yaml"))
    parser.add_argument("--data", type=Path, default=Path("artifacts/market"))
    parser.add_argument("--output", type=Path, default=Path("artifacts/research"))
    parser.add_argument("--workers", type=int, default=1)
    arguments = parser.parse_args()
    started = perf_counter()
    if not 1 <= arguments.workers <= 8:
        parser.error("Workers must be between 1 and 8.")
    if arguments.output.exists():
        parser.error("Choose a new output directory to avoid mixing runs.")
    config_bytes = arguments.config.read_bytes()
    config = yaml.safe_load(config_bytes)
    bounds = list(partitions(config["folds"]))
    if not bounds or not config["symbols"]:
        parser.error("At least one fold and symbol is required.")
    confidence = config["confidence"]
    if not 0.5 <= confidence <= 1:
        parser.error("Confidence must be between 0.5 and 1.")
    tasks = [(fold, symbol) for fold in bounds for symbol in config["symbols"]]
    if len(tasks) != len(set(tasks)) or any(
        not re.fullmatch(r"[A-Za-z0-9_-]+", value)
        for fold, symbol in tasks
        for value in (fold[0], symbol)
    ):
        parser.error("Use unique symbols and safe fold and symbol identifiers.")
    manifest = verify_market(arguments.data)
    source_paths = sorted(Path(__file__).resolve().parent.glob("*.py"))
    code_hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in source_paths}
    arguments.output.mkdir(parents=True)
    if arguments.workers == 1:
        jobs = [run_job(task, arguments.data, arguments.output, config) for task in tasks]
    else:
        with ProcessPoolExecutor(max_workers=arguments.workers) as pool:
            jobs = list(
                pool.map(
                    run_job, tasks, repeat(arguments.data), repeat(arguments.output), repeat(config)
                )
            )
    results = [row for job, _ in jobs for row in job]
    memory = [peak for _, peak in jobs if peak is not None]
    report = {
        "checkout_head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "source_commit": manifest["source_git_commit"],
        "metadata_commit": manifest["export_metadata_git_commit"],
        "quotes_sha256": manifest["quotes_sha256"],
        "implementation_sha256": code_hashes,
        "config_sha256": hashlib.sha256(config_bytes).hexdigest(),
        "config": config,
        "dependencies": {
            package: importlib.metadata.version(package)
            for package in ("numpy", "duckdb", "hmmlearn", "scipy", "pyarrow", "pandas")
        },
        "peak_worker_memory_bytes": max(memory, default=None),
        "elapsed_seconds": perf_counter() - started,
        "annualization": "Sharpe, Sortino and volatility use observed returns at scale 1. Annual return and Calmar are unavailable without a verified calendar.",
        "blocked": BLOCKED,
        "results": results,
    }
    path = arguments.output / "summary.json"
    path.write_text(
        json.dumps(report, indent=2, allow_nan=False, default=str) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
