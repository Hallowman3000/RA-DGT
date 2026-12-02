from datetime import datetime, timedelta

import pytest

from radgt.risk import evaluate
from radgt.simulation import Decision, GridConfig, Quote, simulate

START = datetime(2024, 1, 1)


def prices(*mids):
    return [Quote(START + timedelta(minutes=5 * i), mid - 1, mid + 1) for i, mid in enumerate(mids)]


def test_boundary_recenter_keeps_balance_and_static_stops():
    quotes = prices(100, 85, 76, 150, 80, 90)
    config = dict(initial_cash=1000, step=0.1, levels=1, order_fraction=0.2, fee_rate=0.01)
    static = simulate(quotes, GridConfig(**config))
    dynamic = simulate(quotes, GridConfig(**config, dynamic=True))
    assert static.stopped_at == quotes[1].time
    assert len(static.fills) == 1
    assert dynamic.resets[0].cash == dynamic.marks[1].cash
    assert dynamic.resets[0].inventory == dynamic.marks[1].inventory
    assert [fill.side for fill in dynamic.fills] == ["buy", "buy", "sell", "buy"]
    assert dynamic.fills[0].price == quotes[2].ask
    assert dynamic.fills[2].price == quotes[4].bid
    cash = 1000
    units = 0
    for fill in dynamic.fills:
        direction = 1 if fill.side == "buy" else -1
        units += fill.units * direction
        cash -= fill.units * fill.price * direction + fill.fee
        assert fill.inventory == pytest.approx(units)
        assert fill.cash == pytest.approx(cash)
    terminal = dynamic.marks[-1]
    assert terminal.equity == pytest.approx(cash + units * quotes[-1].bid)
    assert terminal.realized_pnl + terminal.unrealized_pnl == pytest.approx(terminal.equity - 1000)


def test_decision_at_execution_point_is_ineligible():
    quotes = prices(100, 89, 79, 60, 150, 148)
    config = GridConfig(step=0.1, levels=1, dynamic=True)
    signals = [Decision(quotes[1].time, True), Decision(quotes[2].time, False)]
    result = simulate(quotes, config, signals)
    assert [(fill.time, fill.side) for fill in result.fills] == [
        (quotes[3].time, "buy"),
        (quotes[5].time, "sell"),
    ]
    assert all(fill.decision_available_at < fill.trigger_time < fill.time for fill in result.fills)


def test_full_allocation_in_extreme_drop_does_not_borrow():
    result = simulate(prices(200, 100, 50, 2), GridConfig(order_fraction=1, dynamic=True))
    assert all(mark.cash >= 0 and mark.inventory >= 0 for mark in result.marks)
    assert len(result.fills) == 1
    summary = evaluate(result, 2)
    assert summary["max_drawdown"] == pytest.approx(
        1 - result.marks[-1].equity / result.initial_cash
    )
    assert summary["max_inventory_exposure"] == pytest.approx(1)
    assert summary["drawdown_seconds_left_step"] == 300
    assert summary["fees"] == result.fills[0].fee
    assert summary["final_inventory"] == result.fills[0].units


@pytest.mark.parametrize("quotes", [[], [Quote(START, 2, 1)], [Quote(START, 1, 2)] * 2])
def test_reject_bad_quotes(quotes):
    with pytest.raises(ValueError):
        simulate(quotes)


def test_gap_expires_pending_intent_and_suppresses_crossing():
    start, trigger, _ = prices(100, 85, 150)
    after_gap = Quote(trigger.time + timedelta(days=1), 149, 151)
    following = Quote(after_gap.time + timedelta(minutes=5), 146, 148)
    result = simulate([start, trigger, after_gap, following], GridConfig(step=0.1, dynamic=True))
    assert len(result.intents) == 1
    assert result.intents[0].time == trigger.time
    assert not result.fills
    assert result.marks[-1].equity == result.initial_cash


def test_terminal_intent_does_not_force_a_fill():
    result = simulate(prices(100, 85), GridConfig(step=0.1, levels=1, dynamic=True))
    assert len(result.intents) == 1
    assert not result.fills
    assert result.marks[-1].equity == result.initial_cash
    assert evaluate(result, 2)["sortino"] is None
