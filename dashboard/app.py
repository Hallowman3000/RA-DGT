"""Streamlit reader for historical RA-DGT research artifacts."""

import json
import os
import re
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import streamlit as st

from radgt.bars import BarConfig, Tick, build_bars

ROOT = Path(__file__).resolve().parents[1]
MARKET = Path(os.environ.get("RADGT_MARKET", ROOT / "artifacts/market"))
RUN = Path(os.environ.get("RADGT_RUN", ROOT / "artifacts/research"))


def read_json(path):
    if path.is_file():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("expected a JSON object")
            return payload
        except (OSError, ValueError):
            st.error(f"Cannot read {path.name}. Regenerate its artifact.")


@st.cache_data
def quotes_by_day(path, modified, symbol, start, end):
    with duckdb.connect() as db:
        return db.execute(
            """
            SELECT CAST(time AS DATE) AS date, min(bid_low) AS bid_low,
                   max(ask_high) AS ask_high, avg(ask_close-bid_close) AS spread, count(*) AS bars
            FROM read_parquet(?)
            WHERE symbol = ? AND time >= ? AND time < ? + INTERVAL 1 DAY
            GROUP BY 1 ORDER BY 1
            """,
            [str(path), symbol, start, end],
        ).df()


@st.cache_data
def trace(path, modified, time_field):
    if time_field not in ("time", "available_at"):
        raise ValueError("Unsupported trace time field")
    with duckdb.connect() as db:
        data = db.execute(
            f"""
            SELECT * EXCLUDE (position, n) FROM (
                SELECT *, row_number() OVER (ORDER BY {time_field}) AS position, count(*) OVER () AS n
                FROM read_parquet(?)
            )
            WHERE (position - 1) % greatest(1, ceil(n / 9999.0)::BIGINT) = 0 OR position = n
            ORDER BY {time_field}
            """,
            [str(path)],
        ).df()
        return data


def load_trace(path, time_field):
    try:
        return trace(path, path.stat().st_mtime_ns, time_field)
    except (OSError, duckdb.Error):
        st.error(f"Cannot read {path.name}. Regenerate the experiment run.")
        return pd.DataFrame()


def chart_trace(path, fields=None, time_field="time"):
    if path.is_file():
        data = load_trace(path, time_field)
        selected = [
            field for field in data if field != time_field and (fields is None or field in fields)
        ]
        if selected:
            st.plotly_chart(px.line(data, x=time_field, y=selected))
            st.caption("Long traces are sampled evenly, including first and last observations.")


def valid_result_rows(rows):
    if not isinstance(rows, list) or not rows:
        return False
    return all(
        isinstance(row, dict)
        and all(
            isinstance(row.get(key), str) and re.fullmatch(r"[A-Za-z0-9_-]+", row[key])
            for key in ("fold", "symbol", "experiment", "split", "status")
        )
        for row in rows
    )


def synthetic_comparison():
    start = datetime(2025, 1, 1)
    prices = (100, 101, 102, 102, 103, 102, 101, 100, 99, 100, 101, 103)
    ticks = [
        Tick(start + timedelta(seconds=index * 9), index, price, "trade")
        for index, price in enumerate(prices)
    ]
    methods = [
        BarConfig("time", interval=timedelta(seconds=30)),
        BarConfig("ticks", ticks_per_bar=3),
        BarConfig("imbalance", initial_expected_ticks=4, initial_expected_sign=0.5),
    ]
    rows = [
        asdict(bar) | {"method": config.method}
        for config in methods
        for bar in build_bars(ticks, config)
    ]
    st.plotly_chart(
        px.scatter(pd.DataFrame(rows), x="available_at", y="observations", color="method")
    )


st.set_page_config(page_title="RA-DGT Research", layout="wide")
st.title("RA-DGT Research")
page = st.sidebar.radio("View", ["Data and spreads", "Experiments and risk", "Reviews"])
audit = read_json(ROOT / "reports/data_quality/source_manifest.json")

if page == "Data and spreads":
    if audit and audit.get("files") and audit.get("pairs"):
        st.dataframe(
            pd.DataFrame(audit["files"].values())[
                [
                    "path",
                    "rows",
                    "first_timestamp",
                    "last_timestamp",
                    "m5_grid_gaps",
                    "duplicate_timestamp_rows",
                ]
            ],
            hide_index=True,
        )
        symbol = st.selectbox("Instrument", sorted(audit["pairs"]))
        st.json(audit["pairs"][symbol])
        parquet = MARKET / "quotes.parquet"
        if parquet.is_file():
            bounds = st.date_input(
                "Date range", (pd.Timestamp("2025-01-01").date(), pd.Timestamp("2025-03-01").date())
            )
            if len(bounds) == 2:
                try:
                    daily = quotes_by_day(parquet, parquet.stat().st_mtime_ns, symbol, *bounds)
                except (OSError, duckdb.Error):
                    st.error("Cannot query market data. Rebuild the local derivatives.")
                    daily = pd.DataFrame()
                if not daily.empty:
                    st.plotly_chart(px.line(daily, x="date", y=["bid_low", "ask_high"]))
                    st.plotly_chart(
                        px.line(daily, x="date", y="spread", labels={"spread": "Mean close spread"})
                    )
        else:
            st.info("Build local market derivatives to query daily spreads.")
    st.subheader("Financial sampling")
    st.write(
        "Historical data uses M5 bars. Standard tick and tick imbalance bars have synthetic validation only."
    )
    if st.checkbox("Compare bar methods on synthetic ticks"):
        synthetic_comparison()

elif page == "Experiments and risk":
    report = read_json(RUN / "summary.json")
    if report and valid_result_rows(report.get("results")):
        st.caption(
            "Historical simulation. Sharpe and Sortino use observed returns without annualization."
        )
        st.json(report.get("blocked", {}))
        rows = report["results"]
        st.dataframe(pd.json_normalize(rows), hide_index=True)
        fold = st.selectbox("Fold", sorted({row["fold"] for row in rows}))
        symbol = st.selectbox(
            "Instrument", sorted({row["symbol"] for row in rows if row["fold"] == fold})
        )
        choices = [
            row["experiment"]
            for row in rows
            if row["fold"] == fold
            and row["symbol"] == symbol
            and row["split"] == "test"
            and row["status"] == "PASS"
        ]
        if choices:
            experiment = st.selectbox("Experiment", choices)
            output = RUN / fold / symbol / experiment
            st.subheader("Equity and inventory")
            chart_trace(output / "marks.parquet", ["equity", "cash", "inventory_value"])
            fills = output / "fills.parquet"
            if fills.is_file():
                st.dataframe(load_trace(fills, "time"), hide_index=True)
                st.caption("Long fill logs are sampled evenly, including the first and last fills.")
            probabilities = output / "filtered.parquet"
            if probabilities.is_file():
                st.subheader("Filtered state probabilities")
                chart_trace(probabilities, time_field="available_at")
    elif report:
        st.error("The experiment summary is malformed. Regenerate the experiment run.")
    else:
        st.info(
            "Run the historical pilot to populate results. Experiments E3 and E6 require raw events."
        )

else:
    issues = ROOT / "reports/failures/README.md"
    if issues.is_file():
        st.markdown(issues.read_text(encoding="utf-8"))
    else:
        st.info("The issue register is unavailable in this checkout.")
    reports = sorted((ROOT / "reports/agents").glob("*.md"))
    if reports:
        report = st.selectbox("Agent report", reports, format_func=lambda path: path.stem)
        st.markdown(report.read_text(encoding="utf-8"))
