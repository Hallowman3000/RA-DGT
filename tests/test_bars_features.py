from datetime import datetime, timedelta
from math import log

import pytest

from radgt.bars import BarConfig, M5Bar, Tick, build_bars
from radgt.features import CloseBar, build_feature_blocks, build_features

_START = datetime(2021, 11, 1)
_M5 = timedelta(minutes=5)


def _ticks(prices):
    return [
        Tick(_START + timedelta(seconds=index), index, price, "trade", 2)
        for index, price in enumerate(prices)
    ]


def test_imbalance_frozen_threshold_carries_sign_and_updates_only_after_completion():
    ticks = _ticks([10, 9, 9, 9, 8, 10, 10, 9])
    config = BarConfig(
        "imbalance",
        initial_expected_ticks=4,
        initial_expected_sign=-0.5,
        initial_tick_sign=-1,
        ewma_alpha=0.5,
        include_partial=True,
    )
    bars = list(build_bars(ticks, config))
    assert [bar.observations for bar in bars] == [2, 3, 3]
    assert [bar.imbalance for bar in bars] == [-2, -3, 1]
    assert [bar.threshold for bar in bars] == pytest.approx([2, 2.25, 2.625])
    assert [bar.partial for bar in bars] == [False, False, True]


def test_imbalance_matches_carry_forward_and_causal_prefix():
    ticks = _ticks([10, 9, 9, 9, 10, 10, 10, 10, 11])
    config = BarConfig("imbalance", initial_expected_ticks=2, initial_expected_sign=1)
    bars = list(build_bars(ticks, config))
    assert [(bar.observations, bar.imbalance) for bar in bars] == [(4, -2), (2, 2), (2, 2)]
    assert list(build_bars(ticks[:6], config)) == bars[:2]
    assert bars[0].available_at == ticks[3].timestamp


def test_count_bars_preserve_population_and_tie_order():
    ticks = [Tick(_START, index, price, "quote") for index, price in enumerate([4, 3, 5])]
    bars = list(build_bars(ticks, BarConfig("ticks", ticks_per_bar=2, include_partial=True)))
    assert len(bars) == 2
    assert (bars[0].open, bars[0].close, bars[0].tick_kind) == (4, 3, "quote")
    assert bars[0].volume is None
    assert not bars[0].partial and bars[1].partial
    with pytest.raises(ValueError, match="strictly ordered"):
        list(build_bars(ticks[::-1], BarConfig("imbalance")))
    with pytest.raises(ValueError, match="consistent event population"):
        list(build_bars([*ticks, Tick(_START, 3, 1, "trade")], BarConfig("imbalance")))


@pytest.mark.parametrize("method", ["ticks", "imbalance"])
def test_event_estimators_require_actual_tick_records(method):
    with pytest.raises(TypeError, match="requires Tick events"):
        list(build_bars([M5Bar(_START, 1, 2, 1, 1)], BarConfig(method)))


def test_time_tick_bars_use_half_open_buckets_without_empty_bars():
    ticks = [
        Tick(_START, 0, 10, "trade", 2),
        Tick(_START + _M5 - timedelta(seconds=1), 1, 8, "trade", 3),
        Tick(_START + _M5, 2, 9, "trade", 6),
        Tick(_START + 3 * _M5, 3, 11, "trade", 4),
    ]
    bars = list(build_bars(ticks, BarConfig("time")))
    assert [(bar.start, bar.end) for bar in bars] == [
        (_START, _START + _M5),
        (_START + _M5, _START + 2 * _M5),
    ]
    assert (bars[0].open, bars[0].high, bars[0].low, bars[0].close, bars[0].volume) == (
        10,
        10,
        8,
        8,
        5,
    )


def test_time_m5_bars_record_incomplete_buckets_and_exact_bounds():
    source = [
        M5Bar(_START, 10, 12, 9, 11, 5),
        M5Bar(_START + _M5, 11, 14, 8, 13, 7),
        M5Bar(_START + 2 * _M5, 13, 15, 12, 12, 0),
    ]
    bars = list(build_bars(source, BarConfig("time", interval=2 * _M5, include_partial=True)))
    assert len(bars) == 2
    assert (bars[0].open, bars[0].high, bars[0].low, bars[0].close, bars[0].volume) == (
        10,
        14,
        8,
        13,
        12,
    )
    assert (bars[0].observations, bars[0].partial, bars[1].partial) == (2, False, True)
    assert bars[0].available_at == _START + 2 * _M5
    assert list(build_bars(source, BarConfig("time", interval=2 * _M5))) == bars[:1]


def test_feature_history_is_prefix_invariant_and_omits_cross_gap_returns():
    offsets = (0, 1, 2, 4, 5, 6, 7)
    source = [CloseBar(_START + index * _M5, 1 + index, 3 + index) for index in offsets]
    rows = build_features("TEST", source, 3)
    assert [row.observed_time for row in rows] == [
        _START + index * _M5 for index in (1, 2, 5, 6, 7)
    ]
    assert rows[0].log_return == pytest.approx(log(3 / 2))
    assert all(row.available_at == row.observed_time + _M5 for row in rows)
    assert build_features("TEST", source[:5], 3) == rows[:3]
    assert list(build_feature_blocks(rows, block_size=3)) == [rows[2:]]
    assert list(build_feature_blocks(rows, block_size=3, complete_only=False)) == [
        rows[:2],
        rows[2:],
    ]
    assert list(build_feature_blocks(rows[3:], block_size=3, complete_only=False)) == []
    assert list(build_feature_blocks(rows[:-1], block_size=3, complete_only=False)) == [
        rows[:2],
        rows[2:-1],
    ]


def test_feature_rejects_crossed_prices_and_duplicate_labels():
    a = CloseBar(_START, 1, 2)
    with pytest.raises(ValueError, match="uncrossed"):
        build_features("TEST", [CloseBar(_START, 2, 1)], 2)
    with pytest.raises(ValueError, match="unique"):
        build_features("TEST", [a, a], 2)
