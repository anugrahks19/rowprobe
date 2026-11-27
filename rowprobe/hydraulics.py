"""Physically dimensioned EPANET 2.2 models and a simulated sensor adapter."""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from entoolkit import (
    EN_EMITTER, EN_FLOW, EN_INITSTATUS, EN_MINORLOSS,
    EN_PRESSURE, EN_TANKLEVEL, EPANETProject,
)

from .diagnosis import ALL_OPEN, REFERENCE_HEAD, Calibration, Reading

EMITTERS = 8
MEASUREMENT_SECONDS = 20
SETTLE_SECONDS = 5
WINDOW_SECONDS = MEASUREMENT_SECONDS + SETTLE_SECONDS
CLEAN_FILTER_COEFFICIENT = 100.0


@dataclass(frozen=True)
class Layout:
    lengths_m: tuple[float, ...] = (4, 6, 5, 7)
    diameters_mm: tuple[float, ...] = (12, 12, 12, 12)
    emitter_rates: tuple[float, ...] = (2, 2, 2, 2)
    slopes_m: tuple[float, ...] = (0, 0, 0, 0)


@dataclass(frozen=True)
class Scenario:
    name: str
    head_m: float = 10.1
    excess_row: int | None = None
    excess_lph: float = 0
    deficit_row: int | None = None
    deficit_lph: float = 0
    filter_k: float = CLEAN_FILTER_COEFFICIENT

    @property
    def signs(self) -> tuple[int, ...]:
        return tuple(int(row == self.excess_row) - int(row == self.deficit_row) for row in range(4))

    @property
    def status(self) -> str:
        if self.name in ("low_supply", "filter_restriction"):
            return self.name
        return "branch_fault" if any(self.signs) else "healthy"


def network_input(layout: Layout) -> str:
    junctions = ["UP 0 0", "HEADER 0 0"]
    pipes = ["FEED SRC UP 0.8 15 0.02 0 OPEN", "FILTER UP HEADER 0.12 10 0.02 100 OPEN"]
    emitters = []
    coords = ["SRC 0 10", "UP 0 7", "HEADER 0 4"]
    for row in range(4):
        branch_x = 4 * (row + 1)
        start = f"R{row}IN"
        junctions.append(f"{start} 0 0")
        pipes.append(f"V{row} HEADER {start} 0.35 12 0.02 2 OPEN")
        coords.append(f"{start} {branch_x} 4")
        for index in range(EMITTERS):
            node = f"R{row}E{index}"
            previous = start if index == 0 else f"R{row}E{index-1}"
            elevation = (index + 1) * layout.slopes_m[row] / EMITTERS
            junctions.append(f"{node} {elevation:.6f} 0")
            pipes.append(
                f"L{row}_{index} {previous} {node} {layout.lengths_m[row]/EMITTERS:.6f} "
                f"{layout.diameters_mm[row]:.4f} 0.02 0 OPEN"
            )
            emitters.append(f"{node} {layout.emitter_rates[row]/(3600*sqrt(REFERENCE_HEAD)):.10f}")
            coords.append(f"{node} {branch_x} {3-index}")
    sections = [
        ("TITLE", ["RowProbe drip irrigation research bench"]),
        ("JUNCTIONS", junctions),
        ("RESERVOIRS", ["SRC 10.1"]),
        ("PIPES", pipes),
        ("EMITTERS", emitters),
        ("OPTIONS", ["UNITS LPS", "HEADLOSS D-W", "EMITTER EXPONENT 0.5", "ACCURACY 0.0001",
                     "TRIALS 200", "UNBALANCED STOP"]),
        ("TIMES", ["DURATION 0:00"]),
        ("REPORT", ["STATUS NO", "SUMMARY NO"]),
        ("COORDINATES", coords),
        ("END", []),
    ]
    return "\n\n".join(f"[{name}]\n" + "\n".join(rows) for name, rows in sections).rstrip() + "\n"


class HydraulicRig:
    def __init__(self, layout: Layout):
        self.layout = layout
        self.working = TemporaryDirectory(prefix="rowprobe-")
        base = Path(self.working.name)
        network = base / "model.inp"
        network.write_text(network_input(layout), encoding="ascii")
        self.project = EPANETProject()
        try:
            self.project.open(str(network), str(base / "model.rpt"), str(base / "model.bin"))
            self.nodes = {node: self.project.getnodeindex(node) for node in ("SRC", "UP", "HEADER")}
            self.links = {link: self.project.getlinkindex(link) for link in ("FEED", "FILTER", *(f"V{r}" for r in range(4)))}
            self.emitters = [
                [self.project.getnodeindex(f"R{row}E{i}") for i in range(EMITTERS)] for row in range(4)
            ]
        except Exception:
            self.project.delete()
            self.working.cleanup()
            raise

    def __enter__(self) -> HydraulicRig:
        return self

    def __exit__(self, *_):
        try:
            self.project.close()
        finally:
            self.project.delete()
            self.working.cleanup()

    def configure(self, scenario: Scenario) -> None:
        self.project.setnodevalue(self.nodes["SRC"], EN_TANKLEVEL, scenario.head_m)
        self.project.setlinkvalue(self.links["FILTER"], EN_MINORLOSS, scenario.filter_k)
        self.coefficients: dict[int, float] = {}
        for row, nodes in enumerate(self.emitters):
            nominal = self.layout.emitter_rates[row]
            remaining = scenario.deficit_lph if row == scenario.deficit_row else 0.0
            for index, node in reversed(list(enumerate(nodes))):
                reduction = min(remaining, nominal)
                remaining -= reduction
                leak = scenario.excess_lph if row == scenario.excess_row and index == 1 else 0
                # At the same node, two orifices with the same exponent add.
                self.coefficients[node] = (nominal - reduction + leak) / (3600 * sqrt(REFERENCE_HEAD))

    def solve(self, mask: int) -> tuple[Reading, tuple[float, ...]]:
        if not 1 <= mask <= ALL_OPEN:
            raise ValueError("Hydraulic measurement requires at least one open row")
        for row, nodes in enumerate(self.emitters):
            opened = bool(mask & (1 << row))
            self.project.setlinkvalue(self.links[f"V{row}"], EN_INITSTATUS, float(opened))
            # A closed branch has no outlet demand. Removing it also avoids
            # residual flow through EPANET's numerical closed-link penalty.
            for node in nodes:
                self.project.setnodevalue(node, EN_EMITTER, self.coefficients[node] if opened else 0)
        self.project.solveH()
        upstream = self.project.getnodevalue(self.nodes["UP"], EN_PRESSURE)
        downstream = self.project.getnodevalue(self.nodes["HEADER"], EN_PRESSURE)
        flow = self.project.getlinkvalue(self.links["FEED"], EN_FLOW) * 3600
        rows = tuple(self.project.getlinkvalue(self.links[f"V{r}"], EN_FLOW) * 3600 for r in range(4))
        if not all(np.isfinite([flow, upstream, downstream, *rows])) or flow < 0 or downstream <= 0:
            raise RuntimeError("Invalid hydraulic solution")
        if abs(flow - sum(rows)) > 0.015:
            raise RuntimeError("Hydraulic solution fails header mass balance")
        return Reading(mask, flow, upstream, downstream, WINDOW_SECONDS, flow * WINDOW_SECONDS / 3600), rows

    def commission(self) -> Calibration:
        estimates = [[] for _ in range(4)]
        conditions = []
        for head in (8.7, 10.1, 12):
            self.configure(Scenario("healthy", head))
            for row in range(4):
                reading, _ = self.solve(1 << row)
                estimates[row].append(reading.normalized_flow)
            reading, _ = self.solve(ALL_OPEN)
            conditions.append((reading.upstream_m - reading.downstream_m) / reading.flow_lph**2)
        return Calibration(tuple(float(np.mean(row)) for row in estimates), float(np.mean(conditions)))

    def probe(self, scenario: Scenario, seed: int, flow_noise: float = 0.56, head_noise: float = 0.027):
        self.configure(scenario)
        cache: dict[int, tuple[Reading, tuple[float, ...]]] = {}
        counts: dict[int, int] = {}

        def read(mask: int) -> Reading:
            if mask not in cache:
                cache[mask] = self.solve(mask)
            exact, _ = cache[mask]
            count = counts.get(mask, 0)
            counts[mask] = count + 1
            rng = np.random.default_rng([seed, mask, count])
            return Reading(
                mask,
                max(0, exact.flow_lph + float(rng.normal(0, flow_noise))),
                exact.upstream_m + float(rng.normal(0, head_noise)),
                exact.downstream_m + float(rng.normal(0, head_noise)),
                exact.seconds,
                exact.liters,
            )

        return read, cache
