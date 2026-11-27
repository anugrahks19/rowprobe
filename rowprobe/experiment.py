"""Reproducible scenarios, matched comparisons, and demonstration traces."""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

from .diagnosis import ALL_OPEN, adaptive, measure, passive, sequential, verify_repair
from .hydraulics import HydraulicRig, Layout, Scenario, network_input

KINDS = ("healthy", "single_excess", "single_deficit", "filter_restriction", "low_supply", "masked")
METHODS = (passive, sequential, adaptive)
SEED = 26401


def random_layout(rng: np.random.Generator) -> Layout:
    return Layout(
        tuple(rng.uniform(4, 18, size=4)),
        tuple(rng.uniform(10, 14, size=4)),
        tuple(rng.uniform(1.85, 2.2, size=4)),
        tuple(rng.uniform(-0.22, 0.22, size=4)),
    )


def scenario_for(kind: str, rng: np.random.Generator) -> Scenario:
    head = float(rng.uniform(8.5, 12.1))
    first, second = (int(row) for row in rng.choice(4, size=2, replace=False))
    magnitude = float(rng.uniform(8, 12.5))
    if kind == "masked":
        return Scenario(kind, head, first, magnitude, second, magnitude)
    if kind == "single_excess":
        return Scenario(kind, head, first, magnitude)
    if kind == "single_deficit":
        return Scenario(kind, head, deficit_row=first, deficit_lph=magnitude)
    if kind == "filter_restriction":
        return Scenario(kind, head, filter_k=float(rng.uniform(900, 1600)))
    if kind == "low_supply":
        head = float(rng.uniform(5.2, 7.15))
    return Scenario(kind, head)


def benchmark(per_case: int, seed: int) -> tuple[dict, list[dict]]:
    rng = np.random.default_rng(seed)
    records = []
    for kind in KINDS:
        for repeat in range(per_case):
            layout = random_layout(rng)
            scenario = scenario_for(kind, rng)
            probe_seed = int(rng.integers(0, 2**31))
            flow_noise = float(rng.uniform(0.35, 0.85))
            head_noise = float(rng.uniform(0.016, 0.042))
            with HydraulicRig(layout) as rig:
                calibration = rig.commission()
                for method in METHODS:
                    probe, _ = rig.probe(scenario, probe_seed, flow_noise=flow_noise, head_noise=head_noise)
                    report = method(probe, calibration).to_dict()
                    exact = report["status"] == scenario.status and report["signs"] == scenario.signs
                    records.append({
                        "trial": f"{kind}:{repeat+1:02}",
                        "scenario": kind,
                        "seed": probe_seed,
                        "method": method.__name__,
                        "truth": scenario.signs,
                        "observed": report["signs"],
                        "truth_status": scenario.status,
                        "status": report["status"],
                        "exact": exact,
                        "flagged": report["status"] not in ("healthy", "uncertain"),
                        "probes": len(report["steps"]),
                        "seconds": report["seconds"],
                        "liters": report["liters"],
                        "masks": [step["reading"]["mask"] for step in report["steps"]],
                    })
    summary = {
        "engine": "OWA EPANET 2.2",
        "seed": seed,
        "trials": len(KINDS) * per_case,
        "per_case": per_case,
        "probe_seconds": 25,
        "methods": {},
    }
    for method in METHODS:
        rows = [row for row in records if row["method"] == method.__name__]
        masked = [row for row in rows if row["scenario"] == "masked"]
        healthy = [row for row in rows if row["scenario"] == "healthy"]
        summary["methods"][method.__name__] = {
            "exact": sum(row["exact"] for row in rows),
            "masked_exact": sum(row["exact"] for row in masked),
            "masked_detected": sum(row["flagged"] for row in masked),
            "healthy_false_flags": sum(row["flagged"] for row in healthy),
            "abstentions": sum(row["status"] == "uncertain" for row in rows),
            "mean_seconds": round(float(np.mean([row["seconds"] for row in rows])), 2),
            "mean_liters": round(float(np.mean([row["liters"] for row in rows])), 3),
            "masked_seconds": round(float(np.mean([row["seconds"] for row in masked])), 2),
            "masked_liters": round(float(np.mean([row["liters"] for row in masked])), 3),
            "by_case": {
                kind: sum(row["exact"] for row in rows if row["scenario"] == kind) for kind in KINDS
            },
        }
    return summary, records


def demo(kind: str = "masked", seed: int = 149, rows: tuple[int, int] = (0, 2)) -> dict:
    layout = Layout()
    first, second = rows
    if first == second or any(row not in range(4) for row in rows):
        raise ValueError("Select two distinct rows")
    scenarios = {
        "healthy": Scenario("healthy"),
        "masked": Scenario("masked", excess_row=first, excess_lph=8, deficit_row=second, deficit_lph=8),
        "single_excess": Scenario("single_excess", excess_row=first, excess_lph=8),
        "single_deficit": Scenario("single_deficit", deficit_row=second, deficit_lph=8),
        "filter_restriction": Scenario("filter_restriction", filter_k=1200),
        "low_supply": Scenario("low_supply", head_m=5.7),
    }
    scenario = scenarios[kind]
    with HydraulicRig(layout) as rig:
        calibration = rig.commission()
        rig.configure(scenarios["healthy"])
        healthy_total, healthy_rows = rig.solve(ALL_OPEN)
        outcomes = {}
        for method in METHODS:
            sample, exact = rig.probe(scenario, seed)
            outcome = method(sample, calibration).to_dict()
            for step in outcome["steps"]:
                mask = step["reading"]["mask"]
                step["simulated_row_flows_lph"] = exact[mask][1]
            outcomes[method.__name__] = outcome
        repair_cycles = []
        sample, _ = rig.probe(scenario, seed + 1)
        if scenario.excess_row is not None:
            success, checks = verify_repair(sample, calibration, scenario.excess_row)
            repair_cycles.append({"phase": "before_repair", "row": scenario.excess_row,
                                  "verified": success, "checks": [asdict(check) for check in checks]})
        for direction, row in (("excess", scenario.excess_row), ("deficit", scenario.deficit_row)):
            if row is None:
                continue
            scenario = replace(scenario, **{f"{direction}_row": None, f"{direction}_lph": 0})
            sample, _ = rig.probe(scenario, seed + 2 + row)
            success, checks = verify_repair(sample, calibration, row)
            repair_cycles.append({"phase": "after_repair", "row": row,
                                  "verified": success, "checks": [asdict(check) for check in checks]})
    return {
        "engine": "OWA EPANET 2.2",
        "source": "simulation",
        "scenario": kind,
        "seed": seed,
        "truth": scenarios[kind].signs,
        "healthy_all_open_lph": healthy_total.flow_lph,
        "healthy_rows_lph": healthy_rows,
        "calibration": asdict(calibration),
        "results": outcomes,
        "repair_cycles": repair_cycles,
    }


def stress_check(per_group: int, seed: int) -> dict:
    """Exercise weak and noisy masked pairs outside the primary test envelope."""
    rng = np.random.default_rng([seed, 1])
    results = {}
    for group in ("weak_pair", "noisy_pair"):
        counts = {method.__name__: {"exact": 0, "healthy_call": 0, "abstentions": 0}
                  for method in (sequential, adaptive)}
        for _ in range(per_group):
            layout = random_layout(rng)
            case = scenario_for("masked", rng)
            if group == "weak_pair":
                delta = float(rng.uniform(2.5, 4.5))
                case = replace(case, excess_lph=delta, deficit_lph=delta)
            probe_seed = int(rng.integers(0, 2**31))
            flow_noise = float(rng.uniform(1.4, 2.2)) if group == "noisy_pair" else 0.56
            with HydraulicRig(layout) as rig:
                calibration = rig.commission()
                for method in (sequential, adaptive):
                    sample, _ = rig.probe(case, probe_seed, flow_noise=flow_noise)
                    report = method(sample, calibration)
                    counts[method.__name__]["exact"] += int(report.signs == case.signs)
                    counts[method.__name__]["healthy_call"] += int(report.status == "healthy")
                    counts[method.__name__]["abstentions"] += int(report.status == "uncertain")
        results[group] = counts
    return {"seed": seed, "trials_per_group": per_group, "groups": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--per-case", type=int, default=48)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    if args.per_case < 1:
        parser.error("--per-case must be positive")
    args.out.mkdir(parents=True, exist_ok=True)
    summary, records = benchmark(args.per_case, args.seed)
    for name, data in (("summary.json", summary), ("demo.json", demo()),
                       ("stress.json", stress_check(args.per_case, args.seed))):
        (args.out / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    with (args.out / "trials.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(records[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    (args.out / "rowprobe.inp").write_text(network_input(Layout()), encoding="ascii", newline="\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
