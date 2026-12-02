"""Check causal model recursions using direct path enumeration."""

from datetime import datetime, timedelta
from itertools import product
from math import exp, log, pi, sqrt

import numpy as np
import pytest

from radgt.bars import BarConfig, M5Bar, Tick, build_bars
from radgt.features import CloseBar, build_feature_blocks, build_features
from radgt.models import GaussianHMM, HierarchicalHMM, fit_hhmm, fit_hmm


def density(observation, mean, variance):
    return exp(-((observation - mean) ** 2) / (2 * variance)) / sqrt(2 * pi * variance)


def hmm_paths(model, values):
    for states in product(range(len(model.initial)), repeat=len(values)):
        probability = model.initial[states[0]]
        for index, (value, state) in enumerate(zip(values, states, strict=True)):
            if index:
                probability *= model.transition[states[index - 1], state]
            probability *= density(value, model.means[state], model.variances[state])
        yield states[-1], probability


def hmm_oracle(model, values):
    numerators = np.zeros(len(model.initial))
    for state, probability in hmm_paths(model, values):
        numerators[state] += probability
    return numerators / sum(numerators), log(sum(numerators))


def hhmm_oracle(model, blocks, coarse_values):
    """Sum fully enumerated coarse and fine latent paths for a supplied prefix."""
    joint = np.zeros((len(model.initial), len(model.fine_models[0].initial)))
    for coarse_path in product(range(len(model.initial)), repeat=len(blocks)):
        probability = model.initial[coarse_path[0]]
        for index, (state, fine_values, coarse_value) in enumerate(
            zip(coarse_path, blocks, coarse_values, strict=True)
        ):
            if index:
                probability *= model.transition[coarse_path[index - 1], state]
            if coarse_value is not None:
                probability *= density(
                    coarse_value, model.coarse_means[state], model.coarse_variances[state]
                )
            fine_paths = list(hmm_paths(model.fine_models[state], fine_values))
            if index == len(blocks) - 1:
                for end, weight in fine_paths:
                    joint[state, end] += probability * weight
            else:
                probability *= sum(weight for _, weight in fine_paths)
    total = joint.sum()
    return joint / total, log(total)


def test_hmm_matches_enumerated_path_likelihood_and_each_filtered_prefix():
    model = GaussianHMM([0.7, 0.3], [[0.85, 0.15], [0.2, 0.8]], [-0.5, 1.2], [0.9, 0.5])
    values = np.array([-0.1, 0.5, 2.0, -1.0])
    expected = [hmm_oracle(model, values[:length]) for length in range(1, len(values) + 1)]
    np.testing.assert_allclose(model.filter(values), [posterior for posterior, _ in expected])
    assert model.log_likelihood(values) == pytest.approx(expected[-1][1])
    np.testing.assert_allclose(
        model.filter(np.r_[values, 300.0])[: len(values)], model.filter(values)
    )


def hierarchy():
    first = GaussianHMM([0.75, 0.25], [[0.9, 0.1], [0.35, 0.65]], [-0.8, 0.3], [0.4, 0.7])
    second = GaussianHMM([0.25, 0.75], [[0.6, 0.4], [0.2, 0.8]], [0.1, 1.1], [0.6, 0.3])
    return HierarchicalHMM(
        [0.6, 0.4], [[0.85, 0.15], [0.35, 0.65]], [first, second], [-2, 2], [0.9, 0.7]
    )


def test_hhmm_matches_enumerated_prefixes_with_missing_and_delayed_coarse_evidence():
    model = hierarchy()
    blocks = [[-0.8, 0.2], [0.3, 1.0, -0.2], [0.9]]
    coarse = [-1.5, None, 2.0]
    expected = []
    for index, block in enumerate(blocks):
        for end in range(1, len(block) + 1):
            observed_coarse = coarse[index] if end == len(block) else None
            expected.append(
                hhmm_oracle(
                    model, [*blocks[:index], block[:end]], [*coarse[:index], observed_coarse]
                )
            )
    result = model.filter(blocks, coarse)
    np.testing.assert_allclose(result.joint, [posterior for posterior, _ in expected])
    np.testing.assert_allclose(result.coarse, result.joint.sum(axis=2))
    np.testing.assert_allclose(result.joint.sum(axis=(1, 2)), 1)
    assert result.log_likelihood == pytest.approx(expected[-1][1])
    assert model.log_likelihood(blocks, coarse) == pytest.approx(expected[-1][1])

    different_future = model.filter([blocks[0], [0.3, 100.0, 100.0], [100.0]], [-1.5, -30.0, 2.0])
    np.testing.assert_allclose(different_future.joint[:3], result.joint[:3])


def test_coarse_state_posterior_uses_state_dependent_fine_blocks_and_transitions():
    first = GaussianHMM([1], [[1]], [-3], [0.5])
    second = GaussianHMM([1], [[1]], [3], [0.5])
    model = HierarchicalHMM([0.5, 0.5], [[0, 1], [1, 0]], [first, second])
    blocks = [[-3.0, -3.1], [3.1], [-3.0]]
    result = model.filter(blocks)
    assert result.coarse[-1, 0] > 0.99
    assert result.coarse[-2, 1] > 0.99
    assert result.log_likelihood == pytest.approx(hhmm_oracle(model, blocks, [None] * 3)[1])


def test_hmm_remains_normalized_when_naive_probability_products_underflow():
    model = GaussianHMM([0.5, 0.5], [[0.95, 0.05], [0.1, 0.9]], [0, 1], [1, 1])
    values = np.tile([110.0, -110.0], 128)
    posterior = model.filter(values)
    assert np.isfinite(model.log_likelihood(values))
    assert np.isfinite(posterior).all()
    np.testing.assert_allclose(posterior.sum(axis=1), 1)


def test_hmm_fit_recovers_separated_regimes_without_assuming_label_order():
    rng = np.random.default_rng(825)
    expected_labels = np.tile(np.repeat([False, True], 45), 6)
    observations = rng.normal(np.where(expected_labels, 2.0, -2.0), 0.2)
    model = fit_hmm(observations, seed=11, restarts=2, max_iter=100)
    assert model.diagnostics.converged
    np.testing.assert_allclose(np.sort(model.means), [-2, 2], atol=0.1)
    np.testing.assert_allclose(model.transition.sum(axis=1), 1)
    fitted_labels = np.argmax(model.filter(observations), axis=1) == np.argmax(model.means)
    assert np.mean(fitted_labels == expected_labels) >= 0.99
    assert model.diagnostics.log_likelihood == pytest.approx(model.log_likelihood(observations))


def ticks(prices):
    start = datetime(2024, 1, 2)
    offsets = (0, 0, 2, 9, 11, 60, 61, 80)
    return [
        Tick(start + timedelta(seconds=offset), sequence, price, "quote", 1)
        for sequence, (offset, price) in enumerate(zip(offsets[: len(prices)], prices, strict=True))
    ]


def test_tib_sign_ties_and_threshold_updates_match_hand_computed_bars():
    config = BarConfig(
        "imbalance",
        initial_expected_ticks=4,
        initial_expected_sign=0.5,
        ewma_alpha=0.5,
        include_partial=True,
    )
    # + + | + - - - - | +. Across the first two bars, expected sizes
    # are 4 and 3, while expected signed shares are 0.5 and 0.75.
    # The third threshold is max(1, 4 * 0.075) = 1.
    stream = ticks([100, 101, 101, 100, 99, 98, 98, 99])
    first, second, third = list(build_bars(stream, config))
    assert [(bar.observations, bar.imbalance) for bar in (first, second, third)] == [
        (2, 2),
        (5, -3),
        (1, 1),
    ]
    assert [bar.threshold for bar in (first, second, third)] == pytest.approx([2, 2.25, 1])
    assert first.available_at == stream[1].timestamp
    assert second.available_at == stream[6].timestamp
    assert not third.partial
    partial = list(build_bars(stream[:4], config))
    assert partial[0] == first
    assert partial[1].partial and partial[1].imbalance == 0
    assert (second.open, second.high, second.low, second.close, second.volume) == (
        101,
        101,
        98,
        98,
        5,
    )


def test_tick_count_and_time_boundaries_and_aggregate_rejection():
    stream = ticks([100, 101, 99, 98, 105, 106, 107])
    ticks_out = list(build_bars(stream, BarConfig("ticks", ticks_per_bar=3, include_partial=True)))
    assert [bar.observations for bar in ticks_out] == [3, 3, 1]
    assert [bar.partial for bar in ticks_out] == [False, False, True]
    minute = BarConfig("time", interval=timedelta(minutes=1))
    time_out = list(build_bars(stream, minute))
    assert len(time_out) == 1
    assert time_out[0].observations == 5
    assert time_out[0].close == 105
    assert time_out[0].end == stream[5].timestamp
    aggregated = M5Bar(stream[0].timestamp, 100, 101, 98, 100, 1)
    with pytest.raises(TypeError, match="Tick"):
        list(build_bars([aggregated], BarConfig("imbalance")))


def test_time_m5_partial_gaps_are_visible_and_never_fill_observations():
    start = datetime(2024, 1, 2)
    observed = [
        M5Bar(start + timedelta(minutes=minute), 100, 110, 90, 105, 1)
        for minute in [0, 10, 30, 35, 40]
    ]
    complete = list(build_bars(observed, BarConfig("time", interval=timedelta(minutes=15))))
    assert len(complete) == 1
    assert complete[0].start == observed[2].timestamp
    all_bars = list(
        build_bars(
            observed, BarConfig("time", interval=timedelta(minutes=15), include_partial=True)
        )
    )
    assert [(bar.observations, bar.partial) for bar in all_bars] == [(2, True), (3, False)]
    assert all_bars[0].available_at == start + timedelta(minutes=15)


def test_feature_prefix_availability_and_block_boundaries_survive_future_perturbation():
    start = datetime(2024, 1, 2)
    cadence = timedelta(minutes=5)
    indices = [0, 1, 2, 3, 6, 7, 8, 9]
    bars = [CloseBar(start + index * cadence, 10 + index, 12 + index) for index in indices]
    baseline = build_features("TEST", bars, 2)
    assert [row.observed_time for row in baseline] == [
        bars[index].observed_time for index in [1, 2, 3, 5, 6, 7]
    ]
    assert [row.block_id for row in baseline] == [0, 0, 1, 2, 2, 3]
    assert [row.block_offset for row in baseline] == [0, 1, 0, 0, 1, 0]
    assert baseline[0].log_return == pytest.approx(log(12 / 11))
    assert all(row.available_at == row.observed_time + cadence for row in baseline)
    future = [CloseBar(bar.observed_time, 200.0, 202.0) for bar in bars[3:]]
    assert build_features("TEST", [*bars[:3], *future], 2)[:2] == baseline[:2]
    full = list(build_feature_blocks(baseline, block_size=2))
    assert [[row.block_id for row in group] for group in full] == [[0, 0], [2, 2]]
    clipped = list(build_feature_blocks(baseline[1:], block_size=2, complete_only=False))
    assert [group[0].block_id for group in clipped] == [1, 2, 3]


def test_hhmm_fit_recovers_separated_coarse_states_with_variable_blocks():
    rng = np.random.default_rng(581)
    coarse_state = np.repeat([False, True, False, True, False, True], 10)
    coarse_observations = rng.normal(np.where(coarse_state, 3.0, -3.0), 0.2)
    blocks = []
    for index, state in enumerate(coarse_state):
        fine_means = np.array([1.0, 2.0]) if state else np.array([-2.0, -1.0])
        fine_state = (np.arange(7 + index % 3) // 3) % 2
        blocks.append(rng.normal(fine_means[fine_state], 0.1))

    model = fit_hhmm(blocks, coarse_observations, seed=73, restarts=3)
    assert model.diagnostics.converged
    np.testing.assert_allclose(np.sort(model.coarse_means), [-3, 3], atol=0.15)
    np.testing.assert_allclose(model.transition.sum(axis=1), 1)
    for fine in model.fine_models:
        np.testing.assert_allclose(fine.transition.sum(axis=1), 1)
    probabilities = model.filter(blocks, coarse_observations).coarse
    block_ends = np.cumsum([len(block) for block in blocks]) - 1
    predicted = np.argmax(probabilities[block_ends], axis=1) == np.argmax(model.coarse_means)
    assert (predicted == coarse_state).mean() >= 0.99
    assert model.diagnostics.log_likelihood == pytest.approx(
        model.log_likelihood(blocks, coarse_observations)
    )


def test_equal_extreme_emissions_preserve_the_latent_prior_and_forbid_nan_coarse_input():
    model = GaussianHMM([0.9, 0.1], [[0.8, 0.2], [0.3, 0.7]], [0, 0], [1, 1])
    values = [1e50, 1e50]
    np.testing.assert_allclose(model.filter(values), [[0.9, 0.1], [0.75, 0.25]])
    assert np.isfinite(model.log_likelihood(values))
    with pytest.raises(ValueError, match="coarse"):
        hierarchy().filter([[0.0]], [float("nan")])


def test_retrospective_decoding_has_a_separate_future_dependent_contract():
    model = GaussianHMM([0.7, 0.3], [[0.999, 0.001], [0.001, 0.999]], [0, 3], [1, 1])
    values = [1.4, 3.0, 3.0, 3.0]
    assert model.filter(values)[0, 0] > 0.5
    np.testing.assert_array_equal(model.decode(values), [1, 1, 1, 1])
    np.testing.assert_array_equal(model.decode(values[:1]), [0])
