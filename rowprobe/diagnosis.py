"""Shared sensor interface and decision policy used in simulation and on the bench."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from itertools import combinations, product
from math import sqrt
from typing import Callable

import numpy as np

REFERENCE_HEAD = 10.0  # m of water
MIN_SUPPLY_HEAD = 7.5
FLOW_FLOOR = 3.5  # normalized L/h for the sequential/repair decisions
MASKS = (3, 5, 6, 9, 10, 12, 1, 2, 4, 8)
ALL_OPEN = 15
BAND_MIN = 3.0


def open_rows(mask: int) -> tuple[int, ...]:
    return tuple(row for row in range(4) if mask & (1 << row))


@dataclass(frozen=True)
class Reading:
    mask: int
    flow_lph: float
    upstream_m: float
    downstream_m: float
    seconds: float
    liters: float

    @property
    def normalized_flow(self) -> float:
        return self.flow_lph * sqrt(REFERENCE_HEAD / max(self.downstream_m, 0.1))


@dataclass(frozen=True)
class Calibration:
    flow_lph: tuple[float, float, float, float]
    clean_filter_k: float  # head loss in meters / (L/h)^2
    sigma_lph: float = 0.8

    def expected(self, mask: int) -> float:
        return sum(self.flow_lph[row] for row in open_rows(mask))

    def residual(self, reading: Reading) -> float:
        return reading.normalized_flow - self.expected(reading.mask)

    def shared_fault(self, reading: Reading) -> str | None:
        if reading.upstream_m < MIN_SUPPLY_HEAD:
            return "low_supply"
        filter_loss = reading.upstream_m - reading.downstream_m
        excess = filter_loss - self.clean_filter_k * reading.flow_lph**2
        if excess > 0.45:
            return "filter_restriction"
        return None


Probe = Callable[[int], Reading]


@dataclass
class Step:
    reading: Reading
    expected_lph: float
    residual_lph: float
    confidence: float | None = None
    candidate: tuple[int, ...] | None = None
    information_bits: float | None = None


@dataclass
class Result:
    method: str
    status: str
    signs: tuple[int, ...]
    steps: list[Step]

    def to_dict(self) -> dict:
        result = asdict(self)
        result["seconds"] = sum(step.reading.seconds for step in self.steps)
        result["liters"] = sum(step.reading.liters for step in self.steps)
        return result


def measure(probe: Probe, calibration: Calibration, mask: int) -> Step:
    reading = probe(mask)
    if reading.mask != mask:
        raise ValueError("Probe returned an unexpected valve pattern")
    expected = calibration.expected(mask) * sqrt(max(reading.downstream_m, 0) / REFERENCE_HEAD)
    return Step(reading, expected, calibration.residual(reading))


def passive(probe: Probe, calibration: Calibration) -> Result:
    initial = measure(probe, calibration, ALL_OPEN)
    status = calibration.shared_fault(initial.reading)
    if status is None:
        threshold = max(FLOW_FLOOR, 3 * calibration.sigma_lph)
        status = "unlocalized" if abs(initial.residual_lph) >= threshold else "healthy"
    return Result("passive", status, (0, 0, 0, 0), [initial])


def sequential(probe: Probe, calibration: Calibration, initial: Step | None = None) -> Result:
    steps = [initial or measure(probe, calibration, ALL_OPEN)]
    shared = calibration.shared_fault(steps[0].reading)
    if shared:
        return Result("sequential", shared, (0, 0, 0, 0), steps)
    signs = []
    for row in range(4):
        step = measure(probe, calibration, 1 << row)
        steps.append(step)
        if step.reading.upstream_m < MIN_SUPPLY_HEAD or step.reading.downstream_m < 2:
            return Result("sequential", "uncertain", (0, 0, 0, 0), steps)
        residual = step.residual_lph
        signs.append(int(np.sign(residual)) if abs(residual) >= max(FLOW_FLOOR, 3 * calibration.sigma_lph) else 0)
    return Result("sequential", "branch_fault" if any(signs) else "healthy", tuple(signs), steps)


def candidates() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    signs: list[tuple[int, ...]] = [(0, 0, 0, 0)]
    deltas: list[list[int]] = [[0, 0, 0, 0]]
    priors = [0.52]
    magnitudes = (-14, -12, -10, -8, -6, -4, 4, 6, 8, 10, 12, 14)
    for size, probability in ((1, 0.26), (2, 0.22)):
        options = list(combinations(range(4), size))
        weight = probability / (len(options) * len(magnitudes) ** size)
        for rows in options:
            for values in product(magnitudes, repeat=size):
                delta = [0, 0, 0, 0]
                for row, value in zip(rows, values):
                    delta[row] = value
                deltas.append(delta)
                signs.append(tuple(int(np.sign(value)) for value in delta))
                priors.append(weight)
    classes, mapping = np.unique(signs, axis=0, return_inverse=True)
    return np.asarray(deltas), classes, mapping, np.log(priors)


DELTAS, CLASSES, MAPPING, LOG_PRIORS = candidates()
PROJECTIONS = {
    mask: DELTAS[:, open_rows(mask)].sum(axis=1) for mask in (ALL_OPEN, *MASKS)
}


def probabilities(log_weights: np.ndarray) -> np.ndarray:
    p = np.exp(log_weights - log_weights.max())
    return p / p.sum()


def entropy(weights: np.ndarray) -> float:
    nonzero = weights[weights > 0]
    return float(-np.sum(nonzero * np.log2(nonzero)))


def information(posterior: np.ndarray, mask: int, sigma: float) -> float:
    """Mutual information for quantized residuals with Gaussian sensor noise."""
    weights = np.bincount(PROJECTIONS[mask] + 28, weights=posterior, minlength=57)
    offsets = np.arange(-int(np.ceil(4 * sigma)), int(np.ceil(4 * sigma)) + 1)
    kernel = np.exp(-0.5 * (offsets / sigma) ** 2)
    kernel /= kernel.sum()
    return max(0.0, entropy(np.convolve(weights, kernel)) - entropy(kernel))


def distinguishes_pairs(steps: list[Step]) -> bool:
    codes = {tuple(bool(step.reading.mask & (1 << row)) for step in steps) for row in range(4)}
    return len(codes) == 4


def adaptive(probe: Probe, calibration: Calibration) -> Result:
    initial = measure(probe, calibration, ALL_OPEN)
    shared = calibration.shared_fault(initial.reading)
    steps = [initial]
    empty = (0, 0, 0, 0)
    if shared:
        return Result("adaptive", shared, empty, steps)

    sigma = max(0.5, calibration.sigma_lph)
    log_weights = LOG_PRIORS.copy()
    residual_scores = np.zeros(len(DELTAS))
    masks = set(MASKS)
    step = initial
    for _ in range(4):
        mask = step.reading.mask
        residual = (step.residual_lph - PROJECTIONS[mask]) / sigma
        residual_scores += residual**2
        log_weights -= 0.5 * residual**2
        posterior = probabilities(log_weights)
        classes = np.bincount(MAPPING, weights=posterior)
        choice = int(classes.argmax())
        signs = tuple(int(x) for x in CLASSES[choice])
        confidence = float(classes[choice])
        step.confidence = confidence
        step.candidate = signs

        # A normal aggregate cannot rule out opposite faults sharing every probe.
        # The coverage rule still applies when the healthy prior is dominant.
        class_fit = residual_scores[MAPPING == choice].min() / len(steps)
        if confidence >= 0.97 and distinguishes_pairs(steps) and class_fit <= 6.25:
            return Result("adaptive", "branch_fault" if any(signs) else "healthy", signs, steps)
        if len(steps) >= 4:
            break
        next_mask = max((mask for mask in MASKS if mask in masks), key=lambda item: information(posterior, item, sigma))
        gain = information(posterior, next_mask, sigma)
        masks.remove(next_mask)
        step = measure(probe, calibration, next_mask)
        step.information_bits = gain
        steps.append(step)
        if calibration.shared_fault(step.reading) or step.reading.downstream_m < 2:
            return Result("adaptive", "uncertain", empty, steps)

    # Direct scans provide an interpretable fallback on out-of-model signals.
    for row in range(4):
        mask = 1 << row
        if not any(old.reading.mask == mask for old in steps):
            steps.append(measure(probe, calibration, mask))
    by_mask = {step.reading.mask: step for step in steps}
    if any(
        by_mask[1 << row].reading.upstream_m < MIN_SUPPLY_HEAD
        or by_mask[1 << row].reading.downstream_m < 2
        for row in range(4)
    ):
        return Result("adaptive", "uncertain", empty, steps)
    limit = max(FLOW_FLOOR, 3 * sigma)
    signs = tuple(
        int(np.sign(by_mask[1 << row].residual_lph)) if abs(by_mask[1 << row].residual_lph) >= limit else 0
        for row in range(4)
    )
    return Result("adaptive", "branch_fault" if any(signs) else "healthy", signs, steps)


def verify_repair(probe: Probe, calibration: Calibration, row: int) -> tuple[bool, list[Step]]:
    if row not in range(4):
        raise ValueError("Row must be between 0 and 3")
    checks = [measure(probe, calibration, 1 << row) for _ in range(2)]
    limit = max(BAND_MIN, 3 * calibration.sigma_lph)
    return all(
        abs(check.residual_lph) <= limit
        and calibration.shared_fault(check.reading) is None
        and check.reading.downstream_m >= 2
        for check in checks
    ), checks
