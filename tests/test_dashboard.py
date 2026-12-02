"""Exercise Streamlit from a small, isolated checkout-shaped fixture."""

import json
import shutil
from datetime import datetime, timedelta
from pathlib import Path

import duckdb
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def dashboard(tmp_path, monkeypatch):
    app = tmp_path / "dashboard" / "app.py"
    app.parent.mkdir()
    shutil.copyfile(ROOT / "dashboard" / "app.py", app)
    reports = tmp_path / "reports"
    (reports / "data_quality").mkdir(parents=True)
    shutil.copyfile(
        ROOT / "reports" / "data_quality" / "source_manifest.json",
        reports / "data_quality" / "source_manifest.json",
    )
    market = tmp_path / "market"
    market.mkdir()
    research = tmp_path / "research"
    research.mkdir()
    monkeypatch.setenv("RADGT_MARKET", str(market))
    monkeypatch.setenv("RADGT_RUN", str(research))
    return AppTest.from_file(str(app), default_timeout=20), market, research, reports


def _view(app, label):
    app.sidebar.radio[0].set_value(label).run()
    assert not app.exception


def test_dashboard_missing_derivatives_and_review_files(dashboard):
    app, _, _, _ = dashboard
    app.run()
    assert not app.exception
    assert app.selectbox[0].value == "EURUSD"
    assert app.info
    _view(app, "Experiments and risk")
    assert app.info
    _view(app, "Reviews")


def test_dashboard_fixtures_for_all_views(dashboard):
    app, market, research, reports = dashboard
    output = research / "fixture" / "EURUSD" / "E4"
    output.mkdir(parents=True)
    with duckdb.connect() as db:
        db.execute(
            """
            COPY (
                SELECT 'EURUSD' AS symbol, TIMESTAMP '2025-01-02' AS time,
                       1.0 AS bid_low, 1.3 AS ask_high, 1.1 AS bid_close, 1.2 AS ask_close
            ) TO ?
            """,
            [str(market / "quotes.parquet")],
        )
        db.execute(
            """
            COPY (
                SELECT TIMESTAMP '2025-01-02' + idx * INTERVAL 5 MINUTE AS time,
                       1000.0 + idx AS equity, 900.0 AS cash, 100.0 + idx AS inventory_value
                FROM range(10001) AS input(idx)
            ) TO ?
            """,
            [str(output / "marks.parquet")],
        )
        db.execute(
            """
            COPY (SELECT TIMESTAMP '2025-01-02' AS time, 'buy' AS side) TO ?
            """,
            [str(output / "fills.parquet")],
        )
        db.execute(
            """
            COPY (SELECT TIMESTAMP '2025-01-02' AS available_at, 0.25 AS p0, 0.75 AS p1) TO ?
            """,
            [str(output / "filtered.parquet")],
        )
    (research / "summary.json").write_text(
        json.dumps(
            {
                "blocked": {"E3": "Need ticks", "E6": "Need ticks"},
                "results": [
                    {
                        "fold": "fixture",
                        "symbol": "EURUSD",
                        "experiment": "E4",
                        "split": "test",
                        "status": "PASS",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (reports / "failures").mkdir()
    (reports / "failures" / "README.md").write_text("# Fixture issues", encoding="utf-8")
    (reports / "agents").mkdir()
    (reports / "agents" / "01-fixture.md").write_text("# Fixture report", encoding="utf-8")
    app.run()
    assert not app.exception
    assert len(app.get("plotly_chart")) == 2
    app.checkbox[0].check().run()
    assert not app.exception
    assert len(app.get("plotly_chart")) == 3
    _view(app, "Experiments and risk")
    charts = app.get("plotly_chart")
    assert len(charts) == 2
    equity_spec = json.loads(charts[0].proto.spec)
    chart_times = [datetime.fromisoformat(value) for value in equity_spec["data"][0]["x"]]
    assert chart_times == sorted(chart_times)
    assert chart_times[0] == datetime(2025, 1, 2)
    assert chart_times[-1] == datetime(2025, 1, 2) + timedelta(minutes=50_000)
    assert any("E3" in item.value and "E6" in item.value for item in app.json)
    _view(app, "Reviews")
    assert any("# Fixture issues" in item.value for item in app.markdown)
    assert any("# Fixture report" in item.value for item in app.markdown)


def test_dashboard_invalid_data_is_reported(dashboard):
    app, market, research, _ = dashboard
    (market / "quotes.parquet").write_bytes(b"broken parquet")
    (research / "summary.json").write_text("broken JSON", encoding="utf-8")
    app.run()
    assert not app.exception
    assert app.error or app.warning
    _view(app, "Experiments and risk")
    assert app.error or app.warning


def test_dashboard_wrong_summary_shape_is_reported(dashboard):
    app, _, research, _ = dashboard
    (research / "summary.json").write_text('{"results": [{}]}', encoding="utf-8")
    app.run()
    _view(app, "Experiments and risk")
    assert app.error or app.warning or app.info
    assert not app.selectbox
