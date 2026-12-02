"""Causal midpoint returns and ordered observation blocks from paired M5 closes."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import groupby
from math import isfinite, log


@dataclass(frozen=True)
class CloseBar:
    observed_time: datetime
    bid_close: float
    ask_close: float


@dataclass(frozen=True)
class FeatureRow:
    symbol: str
    block_id: int
    observed_time: datetime
    available_at: datetime
    log_return: float
    block_offset: int


def _log_midpoint(bar: CloseBar) -> float:
    bid, ask = bar.bid_close, bar.ask_close
    if not (isfinite(bid) and isfinite(ask) and 0 < bid <= ask):
        raise ValueError("paired closes must be positive, finite, and uncrossed")
    return log(bid + (ask - bid) / 2)


def _validate_block_size(size: int) -> None:
    if type(size) is not int or size < 1:
        raise ValueError("block_size must be a positive integer")


def build_features(
    symbol: str,
    bars: Iterable[CloseBar],
    block_size: int,
    cadence: timedelta = timedelta(minutes=5),
) -> tuple[FeatureRow, ...]:
    """Return causal log-midpoint changes for consecutive observations only.

    A source label is conservatively treated as the opening time of a bar.
    Its complete observation is available one cadence later. A missing bar
    ends any unfinished block and the first close after the gap seeds a new
    return. State estimators can consume a subset of these rows without
    changing block IDs or adding features from beyond the decision time.
    """
    _validate_block_size(block_size)
    if cadence <= timedelta(0):
        raise ValueError("cadence must be positive")
    if not symbol:
        raise ValueError("symbol is required")
    previous_time = None
    previous_log_midpoint = None
    block_id = -1
    offset = block_size
    rows: list[FeatureRow] = []
    epoch = datetime(1970, 1, 1)
    for bar in bars:
        stamp = bar.observed_time
        if stamp.utcoffset() is not None:
            raise ValueError("preserve the source's naive timestamp convention")
        if (stamp - epoch) % cadence:
            raise ValueError("bar timestamp does not lie on the declared cadence")
        midpoint = _log_midpoint(bar)
        if previous_time is not None and stamp <= previous_time:
            raise ValueError("M5 close labels must be unique and strictly increasing")
        if previous_time is not None and stamp - previous_time == cadence:
            if offset == block_size:
                block_id += 1
                offset = 0
            assert previous_log_midpoint is not None
            rows.append(
                FeatureRow(
                    symbol,
                    block_id,
                    stamp,
                    stamp + cadence,
                    midpoint - previous_log_midpoint,
                    offset,
                )
            )
            offset += 1
        else:
            offset = block_size
        previous_time = stamp
        previous_log_midpoint = midpoint
    return tuple(rows)


def build_feature_blocks(
    rows: Iterable[FeatureRow], *, block_size: int, complete_only: bool = True
) -> Iterator[tuple[FeatureRow, ...]]:
    """Group a single series partition without reassigning blocks at the edges.

    Complete-only mode drops any group whose prefix or suffix was removed,
    including a fragment caused by a data gap. Permissive mode retains
    partial block prefixes for held-out realtime filtering. When replay
    begins mid-block, pass the preceding prefix as history or discard the
    suffix before filtering to avoid treating it as a new latent chain.
    """
    _validate_block_size(block_size)
    previous_group = None
    symbol = None
    last_stamp = None
    for identifier, members in groupby(rows, key=lambda row: row.block_id):
        group = tuple(members)
        if previous_group is not None and identifier <= previous_group:
            raise ValueError("feature blocks must be ordered and cannot repeat")
        previous_group = identifier
        first_offset = group[0].block_offset
        for index, row in enumerate(group, first_offset):
            if symbol is not None and row.symbol != symbol:
                raise ValueError("feature blocks require a single symbol")
            if last_stamp is not None and row.observed_time <= last_stamp:
                raise ValueError("feature observations must be strictly increasing")
            if row.block_offset != index or not 0 <= index < block_size:
                raise ValueError("inconsistent feature block offsets")
            symbol, last_stamp = row.symbol, row.observed_time
        if (first_offset == 0 and len(group) == block_size) or (
            not complete_only and first_offset == 0
        ):
            yield group
