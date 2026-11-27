"""Supervised USB wet-bench runner. Raw intake and result logs are written locally."""

from __future__ import annotations

import argparse
import json
import statistics
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import serial

from .diagnosis import ALL_OPEN, Calibration, Reading, adaptive, passive, sequential, verify_repair
from .hydraulics import MEASUREMENT_SECONDS, SETTLE_SECONDS

KPA_PER_M = 9.80665
INTERVAL = 0.25


@dataclass(frozen=True)
class Scale:
    zero_counts: float
    reference_counts: float
    reference_value: float

    def __post_init__(self):
        if not all(np.isfinite([self.zero_counts, self.reference_counts, self.reference_value])):
            raise ValueError("Calibration values must be finite")
        if self.reference_value <= 0 or abs(self.reference_counts - self.zero_counts) < 100:
            raise ValueError("Use two distinct calibration points with a positive reference")

    def decode(self, counts: int) -> float:
        return (counts - self.zero_counts) * self.reference_value / (self.reference_counts - self.zero_counts)

    def encode(self, value: float) -> int:
        return round(self.zero_counts + (self.reference_counts - self.zero_counts) * value / self.reference_value)


@dataclass(frozen=True)
class InstrumentCalibration:
    mass: Scale
    upstream: Scale
    downstream: Scale
    stop_kpa: float

    def __post_init__(self):
        if not 95 <= self.stop_kpa <= 115:
            raise ValueError("Bench pressure trip must be calibrated between 95 and 115 kPa")
        for channel in (self.upstream, self.downstream):
            if not 1200 <= channel.zero_counts <= 3000 or channel.reference_counts <= channel.zero_counts:
                raise ValueError("Pressure channel calibration does not match the documented ADC wiring")
            if not (60 <= channel.reference_value <= 110 and 4500 <= channel.encode(self.stop_kpa) <= 14500):
                raise ValueError("Pressure reference or trip count is outside the supported range")

    @classmethod
    def load(cls, source: dict) -> InstrumentCalibration:
        return cls(*(Scale(**source[key]) for key in ("mass", "upstream", "downstream")), source["stop_kpa"])


@dataclass(frozen=True)
class Sample:
    milliseconds: int
    mask: int
    pressure_up_counts: int
    pressure_down_counts: int
    mass_counts: int


class Controller:
    def __init__(self, port: str, logger):
        self.device = serial.Serial(port=port, baudrate=115200, timeout=1, write_timeout=1)
        self.log = logger
        try:
            time.sleep(2)
            self.device.reset_input_buffer()
            self.request("HELLO", "OK ROWPROBE 1")
            self.request("STOP", "OK STOP")
        except BaseException:
            self.device.close()
            raise

    def request(self, command: str, prefix: str) -> str:
        self.device.write((command + "\n").encode("ascii"))
        line = self.device.readline().decode("ascii", errors="strict").strip()
        if not (line.startswith(prefix) if prefix.endswith(",") else line == prefix):
            raise RuntimeError(f"{command.split()[0]} failed, received {line or 'no response'}")
        return line

    def arm(self, calibration: InstrumentCalibration):
        up = calibration.upstream.encode(calibration.stop_kpa)
        down = calibration.downstream.encode(calibration.stop_kpa)
        self.request(f"ARM {up} {down}", "OK ARM")

    def read(self) -> Sample:
        sample = Sample(*(int(field) for field in self.request("READ", "S,").split(",")[1:]))
        self.log("sample", asdict(sample))
        return sample

    def close(self):
        try:
            self.request("STOP", "OK STOP")
        finally:
            self.device.close()


def estimate(mask: int, first: Sample, stable: list[Sample], sensors: InstrumentCalibration, seconds: float) -> Reading:
    if len(stable) < 21 or any(sample.mask != mask for sample in stable):
        raise ValueError("Too few on-pattern samples")
    timestamp = np.asarray([(sample.milliseconds - stable[0].milliseconds) % 2**32 / 1000 for sample in stable])
    if timestamp[-1] < 18.5 or any(np.diff(timestamp) <= 0) or max(np.diff(timestamp)) > 1:
        raise ValueError("Inadequate sampling window")
    mass = np.asarray([sensors.mass.decode(sample.mass_counts) for sample in stable])
    upstream = np.asarray([sensors.upstream.decode(sample.pressure_up_counts) for sample in stable])
    downstream = np.asarray([sensors.downstream.decode(sample.pressure_down_counts) for sample in stable])
    if max(np.ptp(upstream), np.ptp(downstream)) > 6.0 or not 20 <= np.mean(downstream) <= sensors.stop_kpa:
        raise ValueError("Unstable or out-of-range pressure")
    rate = -float(np.polyfit(timestamp, mass, 1)[0]) * 3.6
    half = len(timestamp) // 2
    first_rate = -float(np.polyfit(timestamp[:half], mass[:half], 1)[0]) * 3.6
    second_rate = -float(np.polyfit(timestamp[half:], mass[half:], 1)[0]) * 3.6
    error = mass - np.polyval(np.polyfit(timestamp, mass, 1), timestamp)
    if rate < 0 or abs(first_rate - second_rate) > max(2.0, 0.18 * rate) or np.std(error) > 2.5:
        raise ValueError("Unstable load cell slope. Check plumbing restraint, air and tank vibration")
    grams = sensors.mass.decode(first.mass_counts) - sensors.mass.decode(stable[-1].mass_counts)
    return Reading(mask, rate, float(np.median(upstream)) / KPA_PER_M,
                   float(np.median(downstream)) / KPA_PER_M, seconds, max(0, grams) / 1000)


class WetRig:
    def __init__(self, controller: Controller, sensors: InstrumentCalibration, log):
        self.controller = controller
        self.sensors = sensors
        self.log = log

    def probe(self, mask: int) -> Reading:
        start = time.monotonic()
        first = self.controller.read()
        self.controller.request(f"SET {mask}", f"OK SET {mask}")
        stable = []
        while True:
            sample = self.controller.read()
            elapsed = time.monotonic() - start
            if sample.mask != mask:
                raise RuntimeError("Controller left the commanded valve pattern")
            if elapsed >= SETTLE_SECONDS:
                stable.append(sample)
            if elapsed >= SETTLE_SECONDS + MEASUREMENT_SECONDS:
                break
            time.sleep(INTERVAL)
        reading = estimate(mask, first, stable, self.sensors, elapsed)
        self.log("reading", asdict(reading))
        return reading

    def commission(self) -> Calibration:
        flows = [
            [self.probe(1 << row).normalized_flow for _ in range(3)]
            for row in range(4)
        ]
        if any(not 12 <= statistics.mean(samples) <= 20 for samples in flows):
            raise ValueError("At least one healthy row differs materially from the documented 16 L/h rig")
        noise = max(0.65, float(np.sqrt(np.mean([statistics.variance(items) for items in flows]))))
        if noise > 1.2:
            raise ValueError("Flow repeatability exceeds 1.2 L/h. Correct the bench setup before diagnosis")
        drop_ratios = []
        for _ in range(3):
            full = self.probe(ALL_OPEN)
            drop_ratios.append((full.upstream_m - full.downstream_m) / full.flow_lph**2)
        return Calibration(tuple(statistics.mean(samples) for samples in flows),
                           max(0, statistics.median(drop_ratios)), noise)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("sample", "commission", "audit", "verify"))
    parser.add_argument("--port", required=True, help="e.g. COM5")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--row", choices=("A", "B", "C", "D"))
    parser.add_argument("--method", choices=("adaptive", "sequential", "passive"), default="adaptive")
    parser.add_argument("--trial", help="Blind fixture ID, e.g. WP-01")
    parser.add_argument("--confirm-wet-rig", action="store_true", help="Confirm the primed rig is supervised")
    args = parser.parse_args()
    if args.mode != "sample" and (not args.confirm_wet_rig or not args.config):
        parser.error("Actuation requires --confirm-wet-rig and measured --config")
    if args.mode == "verify" and not args.row:
        parser.error("Verification requires --row")
    if args.log.exists():
        parser.error("Choose a new log path to preserve the original record")
    config = json.loads(args.config.read_text(encoding="utf-8")) if args.mode != "sample" else {}
    hardware_cal = InstrumentCalibration.load(config["instrument"]) if config else None
    calibrated = Calibration(**config["hydraulic"]) if "hydraulic" in config else None
    if args.mode in ("audit", "verify") and calibrated is None:
        parser.error("Commission healthy hydraulics before using this mode")
    args.log.parent.mkdir(parents=True, exist_ok=True)

    with args.log.open("x", encoding="utf-8", buffering=1) as output:
        def logger(event, body):
            output.write(json.dumps({"event": event, "body": body, "unix_s": time.time()}) + "\n")

        logger("metadata", {"source": "wet_bench", "mode": args.mode, "method": args.method,
                            "trial": args.trial, "port": args.port, "calibration": config or None})
        controller = Controller(args.port, logger)
        try:
            if args.mode == "sample":
                sample_groups = []
                for _ in range(9):
                    sample_groups.append(controller.read())
                    time.sleep(INTERVAL)
                result = {key: statistics.median(getattr(sample, key) for sample in sample_groups)
                          for key in ("pressure_up_counts", "pressure_down_counts", "mass_counts")}
            else:
                rig = WetRig(controller, hardware_cal, logger)
                controller.arm(hardware_cal)
                if args.mode == "commission":
                    calibrated = rig.commission()
                    config["hydraulic"] = asdict(calibrated)
                    temporary = args.config.with_suffix(".tmp")
                    temporary.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
                    temporary.replace(args.config)
                    result = config["hydraulic"]
                elif args.mode == "verify":
                    verified, steps = verify_repair(rig.probe, calibrated, "ABCD".index(args.row))
                    result = {"row": args.row, "verified": verified, "checks": [asdict(step) for step in steps]}
                else:
                    run = {"adaptive": adaptive, "sequential": sequential, "passive": passive}[args.method]
                    result = run(rig.probe, calibrated).to_dict()
            logger("result", result)
            print(json.dumps(result, indent=2))
        except BaseException as exc:
            logger("error", {"type": type(exc).__name__, "message": str(exc)})
            raise
        finally:
            try:
                controller.close()
            except (OSError, RuntimeError, UnicodeError) as exc:
                logger("stop_ack_missing", {"message": str(exc)})
                raise RuntimeError("Check pump shutoff. The controller watchdog should cut power") from exc


if __name__ == "__main__":
    main()
