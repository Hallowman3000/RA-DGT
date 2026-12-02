"""Risk summaries for finite historical simulations."""

from math import expm1, isfinite, log, sqrt
from statistics import fmean, stdev

from .simulation import SimulationResult


def evaluate(result: SimulationResult, periods_per_year: float) -> dict[str, float | int | None]:
    """Use explicit observation-count annualization and a zero reference rate.

    Annualized ratios describe sampled equity and assume the specified number
    of observations per year. They do not correct for gaps or serial dependence.
    """
    if not isfinite(periods_per_year) or periods_per_year <= 0:
        raise ValueError("Annual observation count must be positive and finite")
    equity = [mark.equity for mark in result.marks]
    returns = [right / left - 1 for left, right in zip(equity, equity[1:])]
    peak = result.initial_cash
    maximum_drawdown = 0.0
    drawdown_observations = 0
    drawdown_seconds = 0.0
    for index, mark in enumerate(result.marks):
        peak = max(peak, mark.equity)
        depth = 1 - mark.equity / peak
        maximum_drawdown = max(maximum_drawdown, depth)
        drawdown_observations += depth > 0
        if depth > 0 and index + 1 < len(result.marks):
            drawdown_seconds += (result.marks[index + 1].time - mark.time).total_seconds()
    mean_return = fmean(returns) if returns else None
    factor = sqrt(periods_per_year)
    volatility = stdev(returns) * factor if len(returns) >= 2 else None
    downside = sqrt(fmean(min(value, 0) ** 2 for value in returns)) if returns else None
    annual_return = None
    if returns:
        exponent = log(equity[-1] / result.initial_cash) * (periods_per_year / len(returns))
        try:
            annual_return = expm1(exponent)
        except OverflowError:
            pass
    exposures = [mark.inventory_value / mark.equity for mark in result.marks]
    return {
        "total_return": equity[-1] / result.initial_cash - 1,
        "annualized_return": annual_return,
        "max_drawdown": maximum_drawdown,
        "sharpe": mean_return * periods_per_year / volatility if volatility else None,
        "sortino": mean_return * factor / downside if downside else None,
        "calmar": annual_return / maximum_drawdown
        if maximum_drawdown and annual_return is not None
        else None,
        "annualized_volatility": volatility,
        "fees": sum(fill.fee for fill in result.fills),
        "mean_inventory_exposure": fmean(exposures),
        "max_inventory_exposure": max(exposures),
        "drawdown_observations": drawdown_observations,
        "drawdown_seconds_left_step": drawdown_seconds,
        "final_equity": equity[-1],
        "final_inventory": result.marks[-1].inventory,
        "realized_pnl": result.marks[-1].realized_pnl,
        "unrealized_pnl": result.marks[-1].unrealized_pnl,
        "fill_count": len(result.fills),
        "reset_count": len(result.resets),
    }
