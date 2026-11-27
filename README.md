# RowProbe

**Team GitGoing** · Niveditha V S and Dhiya Binoy · **Track 1 / IoT in Agriculture**

A leak on one drip row and blocked emitters on another can leave the shared header flow unchanged. RowProbe schedules a short diagnostic audit, uses the existing branch valves to split the network into different groups, and measures which groups flow above or below their pressure-corrected healthy expectations. It flags rows for inspection, then checks repairs with two consecutive remeasurements.

## Reproduce the simulation

Tested with CPython 3.14 on 64-bit Windows. The pinned toolkit also ships Linux and macOS binaries.

```text
python -m venv .venv
```

Activate `.venv` or use its Python executable, then run from the repository root.

```text
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m rowprobe.experiment
python -m rowprobe.server
```

Open [the loopback simulation lab](http://127.0.0.1:8765). Choose a fault, two different rows and an optional seed. Click **Run simulation** to solve a fresh scenario in EPANET. Step through the decisions to see pressure, aggregate flow, valve masks and the final diagnosis. The demo's A/C case uses seed 149. The local HTTP service binds to 127.0.0.1.

| Evidence | File |
| --- | --- |
| Protocol and aggregate counts | [Evaluation](docs/evaluation.md), [summary.json](results/summary.json) |
| Trial-level outputs, timing and test water | [trials.csv](results/trials.csv) |
| Weak-fault and higher-noise checks | [stress.json](results/stress.json) |
| Demo sensor and repair trace | [demo.json](results/demo.json) |
| Inspectable EPANET model | [rowprobe.inp](results/rowprobe.inp) |
| Bench assembly, calibration and blinded tests | [Bench protocol](bench/README.md) |
| ESP32 source and PlatformIO configuration | [Firmware](firmware/) |

## Results

EPANET 2.2 evaluation used 288 trials across six seeded case types, with new physical dimensions for each trial and a separate clean commissioning pass. A simple scheduled scan is the strongest comparison.

| On the 48 masked leak + blockage trials | Total-flow baseline | Scheduled row scan | RowProbe |
| --- | ---: | ---: | ---: |
| Both rows and directions correct | 0/48 | 48/48 | 48/48 |
| Average modeled audit time | 25.0 s | 125.0 s | 92.2 s |
| Average modeled test water | 0.447 L | 0.900 L | 1.075 L |

RowProbe matched scheduled localization accuracy and used 26% less modeled time at 19% more modeled water in these masked cases. The first method flags total-flow anomalies and provides no row localization. Its shorter time is for an aggregate check. Both active methods had 0 false flags in the 48 healthy trials.

In separate stress sets, RowProbe located 39/48 weaker pairs and 46/48 regular-size pairs under higher flow noise. The scheduled scan located 20/48 and 47/48, respectively. Treat small deviations and noisy runs as distinct from the main benchmark.

## Implementation

- `rowprobe/hydraulics.py` builds the four-row hydraulic model and runs the official EPANET engine through entoolkit.
- `rowprobe/diagnosis.py` receives the common flow and pressure signals, updates a sparse hypothesis model, and selects the next valve pattern. The scheduled scan is a fallback and a benchmark.
- `rowprobe/bench.py` gives the same controller a serial adapter for measured physical signals. It records raw samples and refuses unstable windows.
- `firmware/src/main.cpp` applies masks to four local valve drivers and has independent pressure, sensor and heartbeat shutoffs.

## Readiness

The simulation outputs reproduced byte for byte from a clean repository clone. Eight Python tests passed, and PlatformIO cross-compiled and linked the firmware for `esp32dev` using `espressif32@6.12.0`. The wet bench is unassembled, and actuator, calibration and blinded wet results are pending. TRL 4 requires recorded laboratory validation of the integrated components. [NASA TRL definitions](https://esto.nasa.gov/trl/)

## Sources

- [EPA EPANET](https://www.epa.gov/water-research/epanet), [Open Water Analytics engine](https://github.com/OpenWaterAnalytics/EPANET) and [entoolkit](https://pypi.org/project/entoolkit/2.2.0/).
- [Singh et al. on micro-irrigation adoption and failure modes in India](https://doi.org/10.1002/ird.70156).
- [de Camargo et al. on measuring clog-related changes in drip lateral hydraulics](https://doi.org/10.1007/s00271-013-0423-z).
- [IEEE Access study on active valve probing in water networks](https://doi.org/10.1109/ACCESS.2026.3728041).
- [Hunter ACC2 documented flow alarm behavior](https://www.hunterirrigation.com/en-metric/support/acc2-flow-alarm-handling).
