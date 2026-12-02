"""Independently constructed ledger and decision-causality examples."""

from datetime import datetime, timedelta

import pytest

from radgt.risk import evaluate
from radgt.simulation import Decision, GridConfig, Quote, simulate

START = datetime(2024, 1, 1)


def quote_series(*mids):
    return tuple(
        Quote(START + timedelta(minutes=5 * index), mid - 1, mid + 1)
        for index, mid in enumerate(mids)
    )


def test_manual_partial_sale_fee_equity_and_residual_cost_basis():
    quotes = quote_series(100, 89, 88, 103, 130)
    config = GridConfig(
        initial_cash=1000,
        step=0.1,
        levels=3,
        order_fraction=0.2,
        fee_rate=0.01,
    )
    result = simulate(quotes, config)
    buy, sell = result.fills
    assert (buy.side, buy.trigger_time, buy.time, buy.price) == (
        "buy",
        quotes[1].time,
        quotes[2].time,
        89,
    )
    assert (sell.side, sell.trigger_time, sell.time, sell.price) == (
        "sell",
        quotes[3].time,
        quotes[4].time,
        129,
    )
    remaining_units = 200 / 89 - 200 / 129
    residual_basis = 202 * (1 - 89 / 129)
    final_mark = result.marks[-1]
    assert final_mark.cash == pytest.approx(996)
    assert final_mark.inventory == pytest.approx(remaining_units)
    assert final_mark.equity == pytest.approx(996 + remaining_units * 129)
    assert final_mark.unrealized_pnl == pytest.approx(remaining_units * 129 - residual_basis)
    assert final_mark.realized_pnl == pytest.approx(198 - 202 * 89 / 129)
    assert final_mark.realized_pnl + final_mark.unrealized_pnl == pytest.approx(
        final_mark.equity - 1000
    )
    risk = evaluate(result, periods_per_year=1)
    assert risk["fees"] == 4
    assert risk["max_drawdown"] == pytest.approx(1 - (798 + 200 * 87 / 89) / 1000)
    assert risk["drawdown_seconds_left_step"] == 300


def test_explicit_regime_gating_does_not_depend_on_future_signal_existence():
    quotes = quote_series(100, 89, 88, 105)
    config = GridConfig(step=0.1)
    no_signals = simulate(quotes, config, decisions=())
    future_signal = simulate(quotes, config, decisions=[Decision(quotes[-1].time, True)])
    baseline = simulate(quotes, config)
    assert no_signals == future_signal
    assert not no_signals.fills
    assert len(baseline.fills) == 1
