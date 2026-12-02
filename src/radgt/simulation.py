"""Finite historical grid experiments using observable bid and ask points."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite


@dataclass(frozen=True, slots=True)
class Quote:
    time: datetime
    bid: float
    ask: float


@dataclass(frozen=True, slots=True)
class Decision:
    available_at: datetime
    enabled: bool


@dataclass(frozen=True, slots=True)
class GridConfig:
    initial_cash: float = 10_000
    step: float = 0.005
    levels: int = 5
    order_fraction: float = 0.1
    fee_rate: float = 0.0002
    dynamic: bool = False
    max_quote_gap: timedelta = timedelta(minutes=5)


@dataclass(frozen=True, slots=True)
class Intent:
    time: datetime
    side: str
    decision_available_at: datetime | None


@dataclass(frozen=True, slots=True)
class Fill:
    time: datetime
    side: str
    price: float
    units: float
    fee: float
    cash: float
    inventory: float
    decision_available_at: datetime | None
    trigger_time: datetime


@dataclass(frozen=True, slots=True)
class Mark:
    time: datetime
    cash: float
    inventory: float
    inventory_value: float
    equity: float
    realized_pnl: float
    unrealized_pnl: float


@dataclass(frozen=True, slots=True)
class Reset:
    time: datetime
    previous_center: float
    new_center: float
    cash: float
    inventory: float


@dataclass(frozen=True, slots=True)
class SimulationResult:
    initial_cash: float
    marks: tuple[Mark, ...]
    fills: tuple[Fill, ...]
    resets: tuple[Reset, ...]
    stopped_at: datetime | None
    intents: tuple[Intent, ...]


def _validate_config(config: GridConfig) -> None:
    values = (config.initial_cash, config.step, config.order_fraction, config.fee_rate)
    if not all(map(isfinite, values)):
        raise ValueError("Grid parameters must be finite")
    if not (
        config.initial_cash > 0
        and config.step > 0
        and type(config.levels) is int
        and 1 <= config.levels <= 1000
        and 0 < config.order_fraction <= 1
        and 0 <= config.fee_rate < 1
        and isinstance(config.max_quote_gap, timedelta)
        and config.max_quote_gap > timedelta(0)
    ):
        raise ValueError("Grid parameters outside supported bounds")
    if 1 + config.step == 1:
        raise ValueError("Grid spacing is too small to represent")


def _levels(center: float, config: GridConfig) -> tuple[float, ...]:
    try:
        levels = tuple(
            center * (1 + config.step) ** i for i in range(-config.levels, config.levels + 1)
        )
    except OverflowError as error:
        raise ValueError("Grid levels outside representable range") from error
    if any(not isfinite(level) or level <= 0 for level in levels) or len(set(levels)) != len(
        levels
    ):
        raise ValueError("Grid levels must be finite, positive and distinct")
    return levels


def simulate(
    quotes: Iterable[Quote],
    config: GridConfig = GridConfig(),
    decisions: Iterable[Decision] | None = None,
) -> SimulationResult:
    """Simulate a single instrument with cash-only initialization.

    Midpoints trigger crossings between observed points. A gap across several
    levels gives one fill opportunity at the next quote. A disabled regime
    vetoes new buy intents while preserving exits. An explicit empty stream
    remains disabled. Use None for the ungated baseline. Static grids stop placing
    intents after a boundary break. Dynamic grids recenter with actual balances.
    Across a cadence gap, expire pending intents and skip quote-crossing
    inference. Long inventory is marked to BID through the final observation.
    """
    _validate_config(config)
    signals = () if decisions is None else tuple(decisions)
    if any(a.available_at >= b.available_at for a, b in zip(signals, signals[1:])):
        raise ValueError("Decision times must increase strictly")
    fills = []
    marks = []
    resets = []
    intents = []
    stopped_at = None
    cash = config.initial_cash
    inventory = cost_basis = realized = 0.0
    notional = cash * config.order_fraction
    cursor = 0
    current_decision = None
    previous = center = 0.0
    previous_time = None
    grid = ()
    pending = None
    for quote in quotes:
        if (
            not isfinite(quote.bid)
            or not isfinite(quote.ask)
            or not 0 < quote.bid <= quote.ask
            or (previous_time is not None and quote.time <= previous_time)
        ):
            raise ValueError("Quotes must be positive, uncrossed and strictly time-ordered")
        while cursor < len(signals) and signals[cursor].available_at < quote.time:
            current_decision = signals[cursor]
            cursor += 1
        mid = quote.bid + (quote.ask - quote.bid) / 2
        contiguous = (
            previous_time is not None and (quote.time - previous_time) <= config.max_quote_gap
        )
        if not contiguous:
            pending = None
        if pending is not None:
            side, trigger_time, decision_time = (
                pending.side,
                pending.time,
                pending.decision_available_at,
            )
            if side == "buy" and cash > 0:
                gross = min(notional, cash / (1 + config.fee_rate))
                units = gross / quote.ask
                if units > 0:
                    fee = gross * config.fee_rate
                    total = gross + fee
                    cash = max(0.0, cash - total)
                    cost_basis += total
                    inventory += units
                    fills.append(
                        Fill(
                            quote.time,
                            side,
                            quote.ask,
                            units,
                            fee,
                            cash,
                            inventory,
                            decision_time,
                            trigger_time,
                        )
                    )
            elif side == "sell" and inventory > 0:
                units = min(inventory, notional / quote.bid)
                if units > 0:
                    gross = units * quote.bid
                    fee = gross * config.fee_rate
                    basis = (units / inventory) * cost_basis
                    inventory -= units
                    cost_basis -= basis
                    cash += gross - fee
                    realized += gross - fee - basis
                    fills.append(
                        Fill(
                            quote.time,
                            side,
                            quote.bid,
                            units,
                            fee,
                            cash,
                            inventory,
                            decision_time,
                            trigger_time,
                        )
                    )
            pending = None
        if not grid:
            center = mid
            grid = _levels(center, config)
        elif stopped_at is None:
            enabled = decisions is None or (
                current_decision is not None and current_decision.enabled
            )
            down = contiguous and enabled and any(mid <= level < previous for level in grid)
            up = contiguous and any(previous < level <= mid for level in grid)
            decision_time = current_decision.available_at if current_decision else None
            if down and cash > 0:
                pending = Intent(quote.time, "buy", decision_time)
            elif up and inventory > 0:
                pending = Intent(quote.time, "sell", decision_time)
            if pending is not None:
                intents.append(pending)
            if mid < grid[0] or mid > grid[-1]:
                if config.dynamic:
                    resets.append(Reset(quote.time, center, mid, cash, inventory))
                    center = mid
                    grid = _levels(center, config)
                else:
                    stopped_at = quote.time
        inventory_value = inventory * quote.bid
        equity = cash + inventory_value
        if not all(map(isfinite, (equity, realized, cost_basis))) or equity <= 0:
            raise ValueError("Marked equity outside representable range")
        marks.append(
            Mark(
                quote.time,
                cash,
                inventory,
                inventory_value,
                equity,
                realized,
                inventory_value - cost_basis,
            )
        )
        previous_time, previous = quote.time, mid
    if not marks:
        raise ValueError("At least one quote is required")
    return SimulationResult(
        config.initial_cash, tuple(marks), tuple(fills), tuple(resets), stopped_at, tuple(intents)
    )
