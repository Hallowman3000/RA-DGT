"""One-dimensional Gaussian HMM and a two-level, block-structured HHMM."""

import warnings
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.special import logsumexp

FloatArray = NDArray[np.float64]
LOG_2PI = np.log(2 * np.pi)
VARIANCE_FLOOR = 1e-6


@dataclass(frozen=True)
class Restart:
    iterations: int
    log_likelihood: float | None
    converged: bool
    reason: str


@dataclass(frozen=True)
class FitDiagnostics:
    converged: bool
    iterations: int
    log_likelihood: float
    n_parameters: int
    n_observations: int
    aic: float
    bic: float
    restarts: tuple[Restart, ...]


@dataclass(frozen=True)
class HierarchicalFilter:
    coarse: FloatArray
    joint: FloatArray
    log_likelihood: float


@dataclass(frozen=True)
class HierarchicalDecode:
    coarse: NDArray[np.intp]
    fine: NDArray[np.intp]


def _vector(values: ArrayLike, name: str) -> FloatArray:
    vector = np.asarray(values, dtype=float)
    if vector.ndim != 1 or not vector.size or not np.isfinite(vector).all():
        raise ValueError(f"{name} must be a nonempty, finite one-dimensional sequence")
    return vector


def _probabilities(initial, transition):
    initial = _vector(initial, "initial probabilities")
    transition = np.asarray(transition, dtype=float)
    states = initial.size
    if (
        transition.shape != (states, states)
        or not np.isfinite(transition).all()
        or (initial < 0).any()
        or (transition < 0).any()
        or not np.isclose(initial.sum(), 1.0)
        or not np.allclose(transition.sum(axis=1), 1.0)
    ):
        raise ValueError("initial and transition probabilities must be stochastic")
    return _readonly(initial), _readonly(transition)


def _readonly(values):
    copied = values.copy()
    copied.flags.writeable = False
    return copied


def _gaussian_parameters(means, variances, states):
    means = _vector(means, "Gaussian means")
    variances = _vector(variances, "Gaussian variances")
    if means.size != states or variances.size != states or (variances <= 0).any():
        raise ValueError("Gaussian means and positive variances must match the state count")
    return _readonly(means), _readonly(variances)


def _normal_log_density(observations, means, variances):
    with np.errstate(over="ignore"):
        scaled = (observations[..., None] - means) / np.sqrt(variances)
        return -0.5 * (LOG_2PI + np.log(variances) + scaled**2)


def _log(values):
    with np.errstate(divide="ignore"):
        return np.log(values)


def _normalize(log_weights, axis=-1):
    maximum = np.max(log_weights, axis=axis, keepdims=True)
    if not np.isfinite(maximum).all():
        raise FloatingPointError("observations have no numerically representable probability mass")
    shifted = log_weights - maximum
    normalizer = logsumexp(shifted, axis=axis, keepdims=True)
    return shifted - normalizer, (maximum + normalizer).squeeze(axis)


def _forward(initial, transition, log_emission):
    """Batched normalized forward recursion for equal-length independent paths."""
    maximum = np.max(log_emission, axis=-1, keepdims=True)
    if not np.isfinite(maximum).all():
        raise FloatingPointError("observations have no numerically representable Gaussian density")
    log_emission = log_emission - maximum
    log_transition = _log(transition)
    posterior = np.empty_like(log_emission)
    step_mass = np.empty(log_emission.shape[:2])
    posterior[:, 0], step_mass[:, 0] = _normalize(_log(initial) + log_emission[:, 0])
    for time in range(1, log_emission.shape[1]):
        prediction = logsumexp(posterior[:, time - 1, :, None] + log_transition, axis=1)
        posterior[:, time], step_mass[:, time] = _normalize(prediction + log_emission[:, time])
    return posterior, step_mass + maximum[..., 0]


def _viterbi(initial, transition, emissions):
    """Retrospective maximum probability path for one sequence."""
    maximum = np.max(emissions, axis=-1, keepdims=True)
    if not np.isfinite(maximum).all():
        raise FloatingPointError("observations have no numerically representable density")
    emissions = emissions - maximum
    log_transition = _log(transition)
    scores = _log(initial) + emissions[0]
    parents = np.zeros(emissions.shape, dtype=np.intp)
    for index in range(1, len(emissions)):
        candidates = scores[:, None] + log_transition
        parents[index] = candidates.argmax(axis=0)
        scores = candidates.max(axis=0) + emissions[index]
        scores -= scores.max()
    path = np.empty(len(emissions), dtype=np.intp)
    path[-1] = scores.argmax()
    for index in range(len(emissions) - 1, 0, -1):
        path[index - 1] = parents[index, path[index]]
    return path


@dataclass(frozen=True)
class GaussianHMM:
    initial: FloatArray
    transition: FloatArray
    means: FloatArray
    variances: FloatArray
    diagnostics: FitDiagnostics | None = None

    def __post_init__(self):
        initial, transition = _probabilities(self.initial, self.transition)
        means, variances = _gaussian_parameters(self.means, self.variances, len(initial))
        object.__setattr__(self, "initial", initial)
        object.__setattr__(self, "transition", transition)
        object.__setattr__(self, "means", means)
        object.__setattr__(self, "variances", variances)

    def filter(self, observations: ArrayLike) -> FloatArray:
        """Return p(state at t | observations through t) for each row."""
        return np.exp(self._forward(observations)[0][0])

    def log_likelihood(self, observations: ArrayLike) -> float:
        return float(self._forward(observations)[1].sum())

    def decode(self, observations: ArrayLike) -> NDArray[np.intp]:
        """Return the retrospective Viterbi path, for display and diagnosis."""
        values = _vector(observations, "observations")
        return _viterbi(
            self.initial, self.transition, _normal_log_density(values, self.means, self.variances)
        )

    def _forward(self, observations):
        vector = _vector(observations, "observations")
        return _forward(
            self.initial,
            self.transition,
            _normal_log_density(vector[None, :], self.means, self.variances),
        )


def _blocks(blocks):
    result = tuple(_vector(block, "fine block") for block in blocks)
    if not result:
        raise ValueError("at least one fine block is required")
    return result


def _coarse_vector(values, size, enabled):
    if values is None:
        return np.full(size, np.nan)
    if not enabled:
        raise ValueError("coarse observations require a model with coarse emissions")
    entries = list(values)
    missing = np.array([value is None for value in entries], dtype=bool)
    converted = np.array([np.nan if is_missing else float(value)
                          for value, is_missing in zip(entries, missing)])
    if converted.shape != (size,) or not np.isfinite(converted[~missing]).all():
        raise ValueError("use one finite coarse observation or None per block")
    return converted


@dataclass(frozen=True)
class HierarchicalHMM:
    initial: FloatArray
    transition: FloatArray
    fine_models: tuple[GaussianHMM, ...]
    coarse_means: FloatArray | None = None
    coarse_variances: FloatArray | None = None
    diagnostics: FitDiagnostics | None = None

    def __post_init__(self):
        initial, transition = _probabilities(self.initial, self.transition)
        models = tuple(self.fine_models)
        if len(models) != len(initial) or len({len(model.initial) for model in models}) != 1:
            raise ValueError("each coarse state needs one fine chain with the same state count")
        object.__setattr__(self, "initial", initial)
        object.__setattr__(self, "transition", transition)
        object.__setattr__(self, "fine_models", models)
        if self.coarse_means is not None or self.coarse_variances is not None:
            means, variances = _gaussian_parameters(
                self.coarse_means, self.coarse_variances, len(initial)
            )
            object.__setattr__(self, "coarse_means", means)
            object.__setattr__(self, "coarse_variances", variances)

    def filter(self, blocks, coarse_observations=None) -> HierarchicalFilter:
        """Filter ordered fine prefixes, admitting a supplied coarse observation at block end."""
        blocks = _blocks(blocks)
        coarse = _coarse_vector(coarse_observations, len(blocks), self.coarse_means is not None)
        by_length = _group_blocks(blocks)
        fine_count = len(self.fine_models[0].initial)
        joint = np.empty((sum(map(len, blocks)), len(self.initial), fine_count))
        inner = {}
        for indices, batch in by_length:
            forwards = [
                _forward(model.initial, model.transition, _fine_emissions(model, batch))
                for model in self.fine_models
            ]
            for row, index in enumerate(indices):
                path = np.stack([value[0][row] for value in forwards], axis=1)
                likelihoods = np.stack([value[1][row].cumsum() for value in forwards], axis=1)
                inner[index] = path, likelihoods
        log_prediction = _log(self.initial)
        log_transition = _log(self.transition)
        log_likelihood = 0.0
        offset = 0
        coarse_density = _coarse_emissions(self, coarse)
        for index, block in enumerate(blocks):
            path, likelihoods = inner[index]
            likelihoods[-1] += coarse_density[index]
            common = likelihoods.max(axis=-1, keepdims=True)
            if not np.isfinite(common).all():
                raise FloatingPointError("fine block likelihood is outside floating-point range")
            outer, mass = _normalize((likelihoods - common) + log_prediction)
            joint[offset : offset + len(block)] = np.exp(path + outer[..., None])
            log_likelihood += mass[-1] + common[-1, 0]
            log_prediction = logsumexp(outer[-1, :, None] + log_transition, axis=0)
            offset += len(block)
        return HierarchicalFilter(joint.sum(axis=-1), joint, float(log_likelihood))

    def log_likelihood(self, blocks, coarse_observations=None) -> float:
        return self.filter(blocks, coarse_observations).log_likelihood

    def decode(self, blocks, coarse_observations=None) -> HierarchicalDecode:
        """Decode a full coarse path, then decode the selected fine path per block."""
        blocks = _blocks(blocks)
        coarse = _coarse_vector(coarse_observations, len(blocks), self.coarse_means is not None)
        emission = _coarse_emissions(self, coarse)
        for indices, batch in _group_blocks(blocks):
            for state, model in enumerate(self.fine_models):
                _, masses = _forward(
                    model.initial, model.transition, _fine_emissions(model, batch)
                )
                emission[indices, state] += masses.sum(axis=1)
        path = _viterbi(self.initial, self.transition, emission)
        fine = [self.fine_models[state].decode(block) for block, state in zip(blocks, path)]
        return HierarchicalDecode(path, np.concatenate(fine))


def _controls(seed, restarts, max_iter, tol):
    if restarts < 1 or max_iter < 1 or not np.isfinite(tol) or tol <= 0:
        raise ValueError("restarts, max_iter and tol must be positive")
    return np.random.default_rng(seed)


def _scale(values):
    center = values.mean()
    span = values.std()
    if not np.isfinite(span) or not np.isfinite(center) or span <= 0:
        raise ValueError("training observations require finite, nonzero variation")
    return (values - center) / span, center, span


def _diagnostics(restart, runs, n_parameters, n_observations, log_likelihood):
    return FitDiagnostics(
        restart.converged,
        restart.iterations,
        log_likelihood,
        n_parameters,
        n_observations,
        2 * n_parameters - 2 * log_likelihood,
        float(np.log(n_observations) * n_parameters - 2 * log_likelihood),
        tuple(runs),
    )


def _choose(candidates):
    finite = [
        pair for pair in candidates
        if pair[1].log_likelihood is not None and np.isfinite(pair[1].log_likelihood)
    ]
    if not finite:
        raise RuntimeError("no fitting restart yielded a finite model")
    return max(finite, key=lambda pair: (pair[1].converged, pair[1].log_likelihood))


def _restart(history, max_iter, tol, offset=0.0):
    delta = np.diff(history)
    if (delta < -max(tol, 1e-6)).any():
        reason = "likelihood decreased"
    elif len(history) > 1 and abs(delta[-1]) <= tol:
        reason = "tolerance reached"
    elif len(history) >= max_iter:
        reason = "iteration limit"
    else:
        reason = "stopped without converging"
    return Restart(len(history), float(history[-1] - offset), reason == "tolerance reached", reason)


def fit_hmm(train, n_states=2, *, seed=0, restarts=3, max_iter=100, tol=1e-4):
    """Fit a Gaussian baseline with hmmlearn and score it with causal forward recursion."""
    from hmmlearn.hmm import GaussianHMM as Estimator
    from sklearn.exceptions import ConvergenceWarning

    rng = _controls(seed, restarts, max_iter, tol)
    values = _vector(train, "training observations")
    if n_states < 1 or len(values) <= n_states:
        raise ValueError("training observations must outnumber the positive state count")
    standardized, center, span = _scale(values)
    offset = len(values) * np.log(span)
    candidates = []
    runs = []
    for _ in range(restarts):
        estimator = Estimator(
            n_components=n_states,
            covariance_type="diag",
            n_iter=max_iter,
            tol=tol,
            min_covar=VARIANCE_FLOOR,
            random_state=int(rng.integers(np.iinfo(np.int32).max)),
        )
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", ConvergenceWarning)
                estimator.fit(standardized[:, None])
            history = list(estimator.monitor_.history)
            model = GaussianHMM(
                estimator.startprob_,
                estimator.transmat_,
                estimator.means_[:, 0] * span + center,
                estimator.covars_[:, 0, 0] * span**2,
            )
            likelihood = model.log_likelihood(values)
            history.append(likelihood + offset)
            outcome = _restart(history, max_iter, tol, offset)
            outcome = Restart(len(history) - 1, likelihood, outcome.converged, outcome.reason)
        except (ValueError, FloatingPointError, np.linalg.LinAlgError) as error:
            runs.append(Restart(len(estimator.monitor_.history), None, False, str(error)))
            continue
        candidates.append((model, outcome))
        runs.append(outcome)
    model, best = _choose(candidates)
    parameters = n_states - 1 + n_states * (n_states - 1) + 2 * n_states
    diagnostics = _diagnostics(best, runs, parameters, len(values), best.log_likelihood)
    return GaussianHMM(model.initial, model.transition, model.means, model.variances, diagnostics)


def _group_blocks(blocks):
    by_length = {}
    for index, block in enumerate(blocks):
        by_length.setdefault(len(block), []).append(index)
    return [
        (indices, np.stack([blocks[index] for index in indices]))
        for indices in by_length.values()
    ]


def _fine_emissions(model, batch):
    return _normal_log_density(batch, model.means, model.variances)


def _coarse_emissions(model, observations):
    result = np.zeros((len(observations), len(model.initial)))
    known = np.isfinite(observations)
    if known.any():
        result[known] = _normal_log_density(
            observations[known], model.coarse_means, model.coarse_variances
        )
    return result


def _smooth(initial, transition, emissions):
    """Return path masses, marginal and pair probabilities under one chain."""
    forward, masses = _forward(initial, transition, emissions)
    log_transition = _log(transition)
    backward = np.zeros_like(forward)
    for t in range(emissions.shape[1] - 2, -1, -1):
        terms = emissions[:, t + 1] + backward[:, t + 1]
        backward[:, t] = (
            logsumexp(log_transition + terms[:, None, :], axis=-1) - masses[:, t + 1, None]
        )
    marginal, _ = _normalize(forward + backward)
    pair = (
        forward[:, :-1, :, None]
        + log_transition
        + (emissions[:, 1:] + backward[:, 1:])[:, :, None, :]
        - masses[:, 1:, None, None]
    )
    return masses.sum(axis=1), np.exp(marginal), np.exp(pair)


def _normalized(counts, previous):
    totals = counts.sum(axis=-1, keepdims=True)
    return np.divide(counts, totals, out=previous.copy(), where=totals > 0)


def _moments(weights, first, second, means, variances):
    updated_means = np.divide(first, weights, out=means.copy(), where=weights > 0)
    updated_second = np.divide(
        second, weights, out=variances + means**2, where=weights > 0
    )
    return updated_means, np.maximum(updated_second - updated_means**2, VARIANCE_FLOOR)


def _hierarchical_step(model, groups, coarse):
    block_emissions = _coarse_emissions(model, coarse)
    fine_stats = []
    for indices, batch in groups:
        stats = [
            _smooth(fine.initial, fine.transition, _fine_emissions(fine, batch))
            for fine in model.fine_models
        ]
        block_emissions[indices] += np.stack([value[0] for value in stats], axis=-1)
        fine_stats.append((indices, batch, stats))
    likelihood, probabilities, edges = _smooth(
        model.initial, model.transition, block_emissions[None, :, :]
    )
    gamma = probabilities[0]
    transition = _normalized(edges[0].sum(axis=0), model.transition)
    fine_models = []
    for state, fine in enumerate(model.fine_models):
        initial = np.zeros_like(fine.initial)
        counts = np.zeros_like(fine.transition)
        weights = np.zeros_like(fine.means)
        first = np.zeros_like(weights)
        second = np.zeros_like(weights)
        for indices, batch, stats in fine_stats:
            _, marginal, pair = stats[state]
            parent = gamma[indices, state]
            weighted = marginal * parent[:, None, None]
            initial += weighted[:, 0, :].sum(axis=0)
            counts += np.einsum("btij,b->ij", pair, parent)
            weights += weighted.sum(axis=(0, 1))
            first += np.einsum("btj,bt->j", weighted, batch)
            second += np.einsum("btj,bt->j", weighted, batch**2)
        means, variances = _moments(weights, first, second, fine.means, fine.variances)
        fine_models.append(
            GaussianHMM(
                _normalized(initial, fine.initial),
                _normalized(counts, fine.transition),
                means,
                variances,
            )
        )
    means, variances = model.coarse_means, model.coarse_variances
    known = np.isfinite(coarse)
    if known.any():
        observed = coarse[known]
        weight = gamma[known]
        means, variances = _moments(
            weight.sum(axis=0), observed @ weight, (observed**2) @ weight, means, variances
        )
    return float(likelihood[0]), HierarchicalHMM(
        gamma[0], transition, tuple(fine_models), means, variances
    )


def _initial_hierarchy(rng, blocks, coarse, n_coarse, n_fine):
    block_scale = np.array([np.mean(block**2) for block in blocks])
    ranking = np.argsort(block_scale + rng.normal(0, 0.1, len(blocks)))
    fine_models = []
    for group in np.array_split(ranking, n_coarse):
        sample = np.concatenate([blocks[index] for index in group])
        means = np.quantile(sample, np.linspace(0.15, 0.85, n_fine))
        means += rng.normal(0, 0.15, n_fine)
        fine_models.append(
            GaussianHMM(
                np.full(n_fine, 1 / n_fine),
                _persistent(rng, n_fine),
                means,
                np.full(n_fine, max(float(sample.var()) / 2, VARIANCE_FLOOR)),
            )
        )
    coarse_means = coarse_variances = None
    if np.isfinite(coarse).any():
        coarse_means = np.nanquantile(coarse, np.linspace(0.15, 0.85, n_coarse))
        rng.shuffle(coarse_means)
        coarse_variances = np.ones(n_coarse)
    return HierarchicalHMM(
        np.full(n_coarse, 1 / n_coarse),
        _persistent(rng, n_coarse),
        tuple(fine_models),
        coarse_means,
        coarse_variances,
    )


def _persistent(rng, count):
    concentrations = np.ones((count, count)) + 4 * np.eye(count)
    return np.stack([rng.dirichlet(row) for row in concentrations])


def fit_hhmm(
    train_blocks,
    coarse_observations=None,
    *,
    n_coarse=2,
    n_fine=2,
    seed=0,
    restarts=3,
    max_iter=100,
    tol=1e-4,
):
    """Fit nested Gaussian chains by jointly weighted forward-backward EM."""
    rng = _controls(seed, restarts, max_iter, tol)
    blocks = _blocks(train_blocks)
    values = np.concatenate(blocks)
    if min(n_coarse, n_fine) < 1 or len(blocks) <= n_coarse or len(values) <= n_fine:
        raise ValueError("training blocks and values must outnumber the respective state counts")
    _, center, span = _scale(values)
    standardized = tuple((block - center) / span for block in blocks)
    groups = _group_blocks(standardized)
    coarse = _coarse_vector(coarse_observations, len(blocks), True)
    known = np.isfinite(coarse)
    offset = len(values) * np.log(span)
    coarse_center, coarse_span = 0.0, 1.0
    if known.any():
        if known.sum() <= n_coarse:
            raise ValueError("observed coarse values must outnumber coarse states")
        coarse[known], coarse_center, coarse_span = _scale(coarse[known])
        offset += known.sum() * np.log(coarse_span)
    runs = []
    candidates = []
    for _ in range(restarts):
        model = _initial_hierarchy(rng, standardized, coarse, n_coarse, n_fine)
        history = []
        try:
            for _ in range(max_iter + 1):
                likelihood, updated = _hierarchical_step(model, groups, coarse)
                history.append(likelihood)
                if len(history) > max_iter or (
                    len(history) > 1 and likelihood - history[-2] <= tol
                ):
                    break
                model = updated
            outcome = _restart(history, max_iter + 1, tol, offset)
            outcome = Restart(
                len(history) - 1, outcome.log_likelihood, outcome.converged, outcome.reason
            )
            candidates.append((model, outcome))
            runs.append(outcome)
        except (ValueError, FloatingPointError, np.linalg.LinAlgError) as error:
            runs.append(Restart(len(history), None, False, str(error)))
    model, best = _choose(candidates)
    final_fine = tuple(
        GaussianHMM(
            fine.initial,
            fine.transition,
            fine.means * span + center,
            fine.variances * span**2,
        )
        for fine in model.fine_models
    )
    means = variances = None
    if known.any():
        means = model.coarse_means * coarse_span + coarse_center
        variances = model.coarse_variances * coarse_span**2
    parameters = (
        n_coarse - 1
        + n_coarse * (n_coarse - 1)
        + n_coarse * (n_fine - 1 + n_fine * (n_fine - 1) + 2 * n_fine)
        + (2 * n_coarse if known.any() else 0)
    )
    diagnostics = _diagnostics(
        best, runs, parameters, len(values) + int(known.sum()), best.log_likelihood
    )
    return HierarchicalHMM(
        model.initial, model.transition, final_fine, means, variances, diagnostics
    )
