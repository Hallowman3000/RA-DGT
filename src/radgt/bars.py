"""Historical time aggregation and event-based sampling for software validation."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import chain
from math import isfinite
from typing import Literal

TickKind = Literal["trade", "quote"]
Sampling = Literal["time", "ticks", "imbalance"]
_EPOCH = datetime(1970, 1, 1)


@dataclass(frozen=True)
class Tick:
    """Price event with an explicit tie-breaker and trade or quote provenance."""

    timestamp: datetime
    sequence: int
    price: float
    kind: TickKind
    size: float | None = None


@dataclass(frozen=True)
class M5Bar:
    """An aggregated single-side observation with an explicit interval start."""

    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float | None = None


@dataclass(frozen=True)
class SampledBar:
    start: datetime
    end: datetime
    available_at: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float | None
    observations: int
    tick_kind: TickKind | None = None
    imbalance: int | None = None
    threshold: float | None = None
    partial: bool = False


@dataclass(frozen=True)
class BarConfig:
    method: Sampling
    interval: timedelta = timedelta(minutes=5)
    ticks_per_bar: int = 100
    initial_expected_ticks: float = 100.0
    initial_expected_sign: float = 0.2
    ewma_alpha: float = 0.1
    minimum_threshold: float = 1.0
    initial_tick_sign: Literal[-1, 1] = 1
    include_partial: bool = False


def _ticks(observations: Iterable[M5Bar | Tick]) -> Iterator[Tick]:
    previous_key = None
    event_kind = None
    time_awareness = None
    for event in observations:
        if not isinstance(event, Tick):
            raise TypeError("tick sampling requires Tick events, including price and sequence")
        if not isinstance(event.sequence, int) or isinstance(event.sequence, bool):
            raise ValueError("tick sequence must be an integer")
        if event.kind not in ("trade", "quote") or event_kind not in (None, event.kind):
            raise ValueError("provide one consistent event population: trades or quotes")
        event_kind = event.kind
        aware = event.timestamp.utcoffset() is not None
        if time_awareness is not None and aware != time_awareness:
            raise ValueError("tick timestamps must use one consistent time convention")
        time_awareness = aware
        instant = event.timestamp.astimezone(UTC) if aware else event.timestamp
        key = instant, event.sequence
        if previous_key is not None and key <= previous_key:
            raise ValueError("ticks must be unique and strictly ordered by timestamp and sequence")
        if not isfinite(event.price) or event.price <= 0:
            raise ValueError("tick price must be positive and finite")
        _validate_volume(event.size)
        previous_key = key
        yield event


def _validate_volume(value: float | None) -> None:
    if value is not None and (not isfinite(value) or value < 0):
        raise ValueError("observed volume or size must be nonnegative and finite")


def _volume(values: Iterable[float | None]) -> float | None:
    total = 0.0
    for value in values:
        if value is None:
            return None
        total += value
    if not isfinite(total):
        raise ValueError("aggregated volume is outside the supported numeric range")
    return total


def _tick_bar(
    group: list[Tick],
    start: datetime,
    end: datetime,
    *,
    imbalance: int | None = None,
    threshold: float | None = None,
    partial: bool = False,
) -> SampledBar:
    return SampledBar(
        start=start,
        end=end,
        available_at=end,
        open=group[0].price,
        high=max(event.price for event in group),
        low=min(event.price for event in group),
        close=group[-1].price,
        volume=_volume(event.size for event in group),
        observations=len(group),
        tick_kind=group[0].kind,
        imbalance=imbalance,
        threshold=threshold,
        partial=partial,
    )


def _event_bars(observations: Iterable[M5Bar | Tick], config: BarConfig) -> Iterator[SampledBar]:
    imbalance_method = config.method == "imbalance"
    expected_ticks = config.initial_expected_ticks
    expected_sign = config.initial_expected_sign
    sign = config.initial_tick_sign
    previous_price = None
    imbalance = 0
    group: list[Tick] = []
    threshold = None
    for event in _ticks(observations):
        group.append(event)
        if imbalance_method:
            if previous_price is not None and event.price != previous_price:
                sign = 1 if event.price > previous_price else -1
            previous_price = event.price
            imbalance += sign
            if len(group) == 1:
                threshold = max(config.minimum_threshold, expected_ticks * abs(expected_sign))
            assert threshold is not None
            complete = abs(imbalance) >= threshold
        else:
            complete = len(group) == config.ticks_per_bar
        if complete:
            yield _tick_bar(
                group,
                group[0].timestamp,
                event.timestamp,
                imbalance=imbalance if imbalance_method else None,
                threshold=threshold,
            )
            if imbalance_method:
                alpha = config.ewma_alpha
                expected_ticks += alpha * (len(group) - expected_ticks)
                expected_sign += alpha * (imbalance / len(group) - expected_sign)
            group = []
            imbalance = 0
    if group and config.include_partial:
        yield _tick_bar(
            group,
            group[0].timestamp,
            group[-1].timestamp,
            imbalance=imbalance if imbalance_method else None,
            threshold=threshold,
            partial=True,
        )


def _bucket_start(timestamp: datetime, interval: timedelta) -> datetime:
    if timestamp.utcoffset() is not None:
        raise ValueError(
            "time bars require naive timestamps in one declared source time convention"
        )
    return timestamp - (timestamp - _EPOCH) % interval


def _time_tick_bars(observations: Iterable[Tick], config: BarConfig) -> Iterator[SampledBar]:
    group: list[Tick] = []
    start = None
    for event in _ticks(observations):
        bucket = _bucket_start(event.timestamp, config.interval)
        if group and bucket != start:
            assert start is not None
            yield _tick_bar(group, start, start + config.interval)
            group = []
        start = bucket
        group.append(event)
    if group and config.include_partial:
        assert start is not None
        yield _tick_bar(group, start, start + config.interval, partial=True)


def _m5_bar(group: list[M5Bar], start: datetime, interval: timedelta, count: int) -> SampledBar:
    end = start + interval
    return SampledBar(
        start=start,
        end=end,
        available_at=end,
        open=group[0].open,
        high=max(bar.high for bar in group),
        low=min(bar.low for bar in group),
        close=group[-1].close,
        volume=_volume(bar.volume for bar in group),
        observations=len(group),
        partial=len(group) != count,
    )


def _time_m5_bars(observations: Iterable[M5Bar], config: BarConfig) -> Iterator[SampledBar]:
    cadence = timedelta(minutes=5)
    count, remainder = divmod(config.interval, cadence)
    if remainder or count < 1:
        raise ValueError("M5 time bar intervals must be multiples of five minutes")
    group: list[M5Bar] = []
    start = None
    previous = None
    for bar in observations:
        if not isinstance(bar, M5Bar):
            raise TypeError("cannot mix M5 bars and ticks in one time-bar series")
        bucket = _bucket_start(bar.timestamp, config.interval)
        if _bucket_start(bar.timestamp, cadence) != bar.timestamp:
            raise ValueError("M5 observations must lie on the five-minute grid")
        if previous is not None and bar.timestamp <= previous:
            raise ValueError("M5 observations must be unique and strictly increasing")
        previous = bar.timestamp
        prices = bar.open, bar.high, bar.low, bar.close
        if not all(isfinite(price) and price > 0 for price in prices):
            raise ValueError("M5 OHLC prices must be positive and finite")
        if not (bar.low <= min(bar.open, bar.close) <= max(bar.open, bar.close) <= bar.high):
            raise ValueError("M5 OHLC bounds are inconsistent")
        _validate_volume(bar.volume)
        if group and bucket != start:
            assert start is not None
            if len(group) == count or config.include_partial:
                yield _m5_bar(group, start, config.interval, count)
            group = []
        start = bucket
        group.append(bar)
    if group and (len(group) == count or config.include_partial):
        assert start is not None
        yield _m5_bar(group, start, config.interval, count)


def _validate_config(config: BarConfig) -> None:
    if config.method not in ("time", "ticks", "imbalance"):
        raise ValueError(f"unsupported sampling method: {config.method}")
    if config.method == "time" and config.interval <= timedelta(0):
        raise ValueError("time-bar interval must be positive")
    if config.method == "ticks" and (
        type(config.ticks_per_bar) is not int or config.ticks_per_bar < 1
    ):
        raise ValueError("ticks_per_bar must be a positive integer")
    if config.method == "imbalance" and (
        not isfinite(config.initial_expected_ticks)
        or config.initial_expected_ticks < 1
        or not -1 <= config.initial_expected_sign <= 1
        or not 0 < config.ewma_alpha <= 1
        or not isfinite(config.minimum_threshold)
        or config.minimum_threshold < 1
        or type(config.initial_tick_sign) is not int
        or config.initial_tick_sign not in (-1, 1)
    ):
        raise ValueError("invalid imbalance sampling expectations, threshold, or initialization")


def build_bars(
    observations: Iterable[Tick] | Iterable[M5Bar], config: BarConfig
) -> Iterator[SampledBar]:
    """Stream bars with explicit gap and incomplete-group handling.

    Time bars use left-closed, right-open epoch-aligned buckets in the declared
    naive source convention. Incomplete M5 buckets, the last tick-time bucket
    without a later observed watermark, and unfinished tick/event bars are
    omitted unless include_partial is true. Partial time bars must not enter
    strategies as complete observations. No empty buckets are synthesized.

    Imbalance method is a documented research variant: use carry-forward tick
    signs (prior sign at the first tick), start with fixed expectations, and
    update expected size and signed share by EWMA of completed bars only. Each
    threshold equals estimated size times absolute expected sign, floored by
    minimum_threshold, and remains constant within a bar.
    """
    _validate_config(config)
    iterator = iter(observations)
    try:
        first = next(iterator)
    except StopIteration:
        return
    if config.method in ("ticks", "imbalance"):
        yield from _event_bars(chain([first], iterator), config)
    elif isinstance(first, Tick):
        yield from _time_tick_bars(chain([first], iterator), config)
    elif isinstance(first, M5Bar):
        yield from _time_m5_bars(chain([first], iterator), config)
    else:
        raise TypeError("time bars require Tick or M5Bar observations")
