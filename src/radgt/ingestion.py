"""Materialize the audited M5 snapshot as reproducible local research artifacts."""

import argparse
import csv
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

EXPORT_CODES = {
    "EURUSD": "EUR-USD",
    "GBPUSD": "GBP-USD",
    "USDCAD": "USD-CAD",
    "USDCHF": "USD-CHF",
    "USDJPY": "USD-JPY",
    "USOIL": "LIGHT.CMD-USD",
    "XAGUSD": "XAG-USD",
    "XAUUSD": "XAU-USD",
}
COLUMNS = ("time", "open", "high", "low", "close", "volume")
PRICES = COLUMNS[1:5]
CSV_TYPES = "{'time':'VARCHAR','open':'DOUBLE','high':'DOUBLE','low':'DOUBLE','close':'DOUBLE','volume':'DOUBLE'}"
QUOTE_COLUMNS = ", ".join(
    f"{side}.{column} AS {side}_{column}" for side in ("bid", "ask") for column in COLUMNS[1:]
)
BAD_NUMBER = " OR ".join(f"{column} IS NULL OR NOT isfinite({column})" for column in COLUMNS[1:])
BAD_PRICE = " OR ".join(f"{column} <= 0" for column in PRICES)


def _file_hash(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout


def _checked_source(
    repo: Path, relative: str, source_commit: str, expected_hash: str | None = None
) -> str:
    path = repo / relative
    if path.resolve() != path or not path.is_file():
        raise ValueError(f"Source must be a regular file at its tracked path: {relative}")
    blob = _git(repo, "rev-parse", "--verify", "--end-of-options", f"{source_commit}:{relative}")
    worktree_blob = _git(repo, "hash-object", "--no-filters", "--", relative)
    digest = _file_hash(path)
    if blob != worktree_blob or (expected_hash is not None and expected_hash != digest):
        raise ValueError(f"Source bytes do not match recorded provenance: {relative}")
    return digest


def _load_side(conn: duckdb.DuckDBPyConnection, path: Path, side: str) -> None:
    with path.open(encoding="utf-8", newline="") as source:
        if tuple(next(csv.reader(source, strict=True), ())) != COLUMNS:
            raise ValueError(f"Unexpected CSV header in {path.name}")
    conn.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE {side} AS
        SELECT
            CASE WHEN regexp_full_match(time, '[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}} [0-9]{{2}}:[0-9]{{2}}:[0-9]{{2}}')
                 THEN try_strptime(time, '%Y-%m-%d %H:%M:%S') END AS time,
            open, high, low, close, volume
        FROM read_csv(?, columns={CSV_TYPES}, header=true, auto_detect=false,
                      delim=',', quote='"', escape='"', strict_mode=true)
        """,
        [str(path)],
    )
    row_count, invalid_rows, duplicate_rows = conn.execute(
        f"""
        SELECT count(*),
            count(*) FILTER (WHERE
                time IS NULL OR minute(time) % 5 != 0 OR second(time) != 0
                OR {BAD_NUMBER} OR {BAD_PRICE}
                OR volume < 0 OR low > least(open, close) OR high < greatest(open, close)),
            count(*) - count(DISTINCT time)
        FROM {side}
        """
    ).fetchone()
    if not row_count or invalid_rows or duplicate_rows:
        raise ValueError(
            f"Invalid {path.name}: {row_count} rows, {invalid_rows} invalid, "
            f"{duplicate_rows} repeated or null timestamp keys"
        )


def read_quotes(
    conn: duckdb.DuckDBPyConnection, bid_path: Path, ask_path: Path
) -> duckdb.DuckDBPyRelation:
    """Validate one instrument's two source files and return an ordered exact join."""
    _load_side(conn, bid_path, "bid")
    _load_side(conn, ask_path, "ask")
    bid_only, ask_only, crossed = conn.execute(
        """
        SELECT count(*) FILTER (WHERE ask.time IS NULL),
               count(*) FILTER (WHERE bid.time IS NULL),
               count(*) FILTER (WHERE ask.open < bid.open OR ask.close < bid.close)
        FROM bid FULL OUTER JOIN ask ON bid.time = ask.time
        """
    ).fetchone()
    if bid_only or ask_only or crossed:
        raise ValueError(
            f"Invalid BID/ASK alignment for {bid_path.name}: "
            f"{bid_only} BID-only keys, {ask_only} ASK-only keys, "
            f"{crossed} crossed open/close spread proxies"
        )
    return conn.sql(
        f"""
        SELECT bid.time, {QUOTE_COLUMNS}, ask.open - bid.open AS open_spread,
               ask.close - bid.close AS close_spread
        FROM bid INNER JOIN ask ON bid.time = ask.time ORDER BY bid.time
        """
    )


def _export_metadata(repo: Path, commit: str, code: str) -> dict:
    relative = f"data/exports/{code}.json"
    path = repo / relative
    digest = _checked_source(repo, relative, commit)
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Provider export metadata changed during materialization: {relative}")
    export = json.loads(raw)
    if export["code"] != code:
        raise ValueError(f"Unexpected provider instrument code in {relative}")
    return {
        "path": relative,
        "sha256": digest,
        "code": code,
        "default_timezone": export["defaultTimezone"],
        "trade_schedule": export["tradeSchedule"],
        "price_scale": export["priceScale"],
        "pip_value": export["pipValue"],
        "history_metadata": export["histories"],
    }


def _sql_literal(path: Path) -> str:
    return "'" + path.as_posix().replace("'", "''") + "'"


def materialize(repo: Path, output: Path) -> dict:
    """Write quotes.parquet, market.duckdb, and manifest.json to a new directory.

    Source timestamps retain their original timezone-naive semantics. The provider
    export metadata is descriptive and does not specify the CSV clock or coverage.
    """
    repo = repo.resolve()
    if output.is_symlink():
        raise ValueError("Output must not be a symbolic link")
    output = output.resolve()
    if output.exists() or any(output.is_relative_to(repo / name) for name in ("data", ".git")):
        raise ValueError("Output must be a new directory outside data and .git")
    if not output.parent.is_dir():
        raise ValueError("The output parent directory must already exist")

    audited = json.loads((repo / "reports/data_quality/source_manifest.json").read_bytes())
    source_commit = audited["source_git_commit"]
    export_commit = _git(repo, "log", "-1", "--format=%H", "--", "data/exports").decode().strip()
    if not export_commit:
        raise ValueError("Tracked data/exports metadata is required")
    if audited["timestamp_timezone"] != "unknown":
        raise ValueError("Unexpected timestamp support in audit manifest")

    manifest = {
        "version": 2,
        "source_git_commit": source_commit,
        "export_metadata_git_commit": export_commit,
        "timestamp_timezone": None,
        "source_granularity": "M5 quote-side OHLCV",
        "raw_tick_input_verified": False,
        "raw_tick_status": "No event-level tick input used or verified by this materialization",
        "parquet_layout": "Single file ordered by symbol and time with 65536-row groups",
        "duckdb_layout": "Portable quotes view backed by materialized Parquet rows",
        "duckdb_version": duckdb.__version__,
        "instruments": {},
    }

    with TemporaryDirectory(dir=output.parent, prefix=".radgt-materialize-") as temp_dir:
        stage = Path(temp_dir) / "artifacts"
        stage.mkdir()
        parquet = stage / "quotes.parquet"
        with duckdb.connect(str(stage / "market.duckdb"), config={"threads": 1}) as conn:
            for symbol, code in EXPORT_CODES.items():
                sources = {}
                for side in ("bid", "ask"):
                    relative = f"data/{symbol}_M5_{side.upper()}_5years.csv"
                    expected = audited["files"][relative]["sha256"]
                    digest = _checked_source(repo, relative, source_commit, expected)
                    sources[side] = {"path": relative, "sha256": digest}
                quotes = read_quotes(
                    conn, repo / sources["bid"]["path"], repo / sources["ask"]["path"]
                )
                rows, first, last = quotes.aggregate("count(*), min(time), max(time)").fetchone()
                if rows != audited["pairs"][symbol]["matched_timestamps"]:
                    raise ValueError(f"Matched quote count differs from source audit for {symbol}")
                for source in sources.values():
                    if _file_hash(repo / source["path"]) != source["sha256"]:
                        raise ValueError(f"Source changed during materialization: {source['path']}")

                manifest["instruments"][symbol] = {
                    "rows": rows,
                    "first_timestamp": first.isoformat(sep=" "),
                    "last_timestamp": last.isoformat(sep=" "),
                    "source_csv": sources,
                    "provider_export_metadata": _export_metadata(repo, export_commit, code),
                }
                conn.execute(
                    "CREATE TEMP TABLE IF NOT EXISTS paired AS SELECT ?::VARCHAR AS symbol, q.* "
                    "FROM quotes AS q WHERE false",
                    [symbol],
                )
                conn.execute("INSERT INTO paired SELECT ?, q.* FROM quotes AS q", [symbol])
                del quotes

            conn.execute(
                f"""
                COPY (SELECT * FROM paired ORDER BY symbol, time) TO {_sql_literal(parquet)}
                (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 65536)
                """
            )
            conn.execute(
                "CREATE TABLE quote_rows AS SELECT * FROM read_parquet(?)",
                [str(parquet)],
            )
            conn.execute("CREATE VIEW quotes AS SELECT * FROM quote_rows")
            counts = dict(
                conn.execute("SELECT symbol, count(*) FROM quotes GROUP BY symbol").fetchall()
            )
            expected_counts = {
                symbol: item["rows"] for symbol, item in manifest["instruments"].items()
            }
            if counts != expected_counts:
                raise ValueError("Parquet instrument counts differ from validated source counts")

        manifest["quotes_sha256"] = _file_hash(parquet)
        (stage / "manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
        )
        if output.exists():
            raise FileExistsError(output)
        stage.rename(output)
    return manifest


def main() -> None:
    """Build the local artifacts from the command line."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="Git checkout root")
    parser.add_argument("output", type=Path, help="New artifact directory with an existing parent")
    args = parser.parse_args()
    manifest = materialize(args.repo, args.output)
    row_count = sum(item["rows"] for item in manifest["instruments"].values())
    print(f"Materialized {row_count:,} paired M5 rows in {args.output.resolve()}")


if __name__ == "__main__":
    main()
