<div align="center">

# RowProbe

### Active Branch-Valve Diagnostic Scheduler for Drip-Irrigation Networks

*Team GitGoing · Niveditha V S & Dhiya Binoy · Track 1 / IoT in Agriculture*

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![EPANET](https://img.shields.io/badge/EPANET-2.2_(entoolkit)-0EA5E9?style=for-the-badge)](https://www.epa.gov/water-research/epanet)
[![ESP32](https://img.shields.io/badge/Firmware-ESP32_(PlatformIO)-E7352C?style=for-the-badge&logo=espressif&logoColor=white)](firmware/)
[![Accuracy](https://img.shields.io/badge/Masked_Dual_Faults-48%2F48_(100%25)-10B981?style=for-the-badge)](results/summary.json)

**Detect simultaneous leaks and emitter blockages that cancel each other out at the main header — using only existing branch valves, a single header flow/pressure sensor pair, and sparse active group probing.**

</div>

---

## Overview

In agricultural drip-irrigation networks, a **leak on one lateral row** and **clogged emitters on another row** can leave the shared main-header flow completely unchanged — blinding conventional total-flow alarms (`0/48` detection). **RowProbe** solves this masked-fault problem without adding expensive per-row flowmeters: it schedules a short active diagnostic audit, splits the network into informative row subsets using existing branch valves, compares each subset against pressure-corrected healthy expectations, localizes faulty rows and fault directions (leak vs. clog), and confirms repairs via two consecutive clean remeasurements.

---

## Problems Solved

| Micro-Irrigation Monitoring Challenge | How RowProbe Solves It |
| :--- | :--- |
| **Masked simultaneous faults:** Opposite-sign faults (one leaking row + one clogged row) cancel out in header-only telemetry (`0/48` detected by total-flow baselines). | Actively toggles existing branch valves in informative subsets so leaks and clogs can no longer mask each other (`48/48` localized with exact row & direction). |
| **Prohibitive per-row sensor hardware cost:** Installing flowmeters on every drip lateral is uneconomical for Indian smallholder and mid-size farms. | Requires **only one shared header flow + pressure sensor pair** plus existing branch solenoid valves driven by a low-cost **ESP32** controller. |
| **Slow sequential row-by-row scans:** Checking every row individually wastes audit time and disrupts irrigation schedules. | Uses sparse hypothesis updates to choose the next valve mask dynamically, cutting modeled audit time by **26%** (`92.2 s` vs `125.0 s`) with **0 false flags** across 48 healthy trials. |
| **Field safety & unstable hydraulic transients:** Switching valves blindly risks over-pressurization or reading unsettled pipe flow. | Enforces **independent pressure, sensor, and heartbeat shutoffs** in ESP32 firmware (`firmware/src/main.cpp`) and rejects unstable measurement windows in `rowprobe/bench.py`. |

---

## Key Differentiators & Technical Moats

- **100% Masked-Fault Localization (`48/48`) vs. `0/48` Total-Flow Baseline:** Proven across 288 randomized EPANET 2.2 hydraulic trials (fresh physical dimensions per trial + separate clean commissioning pass).
- **Superior Weak-Fault Sensitivity Under Stress:** In separate stress suites, RowProbe located **39/48 weaker dual-fault pairs** vs. **20/48** for a scheduled row scan, while maintaining **0/48 false flags** on healthy networks.
- **Simulation-to-Hardware Continuity:** The exact same Python diagnostic controller (`rowprobe/diagnosis.py`) drives both the official **EPANET 2.2** hydraulic engine (`rowprobe/hydraulics.py`) and the serial **ESP32** bench adapter (`rowprobe/bench.py` ↔ `firmware/src/main.cpp`).

---

## System Architecture

```mermaid
flowchart TD
    subgraph UI["Loopback Simulation Lab (127.0.0.1:8765)"]
        WEB["rowprobe/web/ (HTML/CSS/JS)\nScenario Builder, Valve Masks & Step-by-Step Trace"]
        SRV["rowprobe/server.py (Local HTTP API)"]
    end

    subgraph Core["Active Diagnostic Controller (Python)"]
        DIAG["rowprobe/diagnosis.py\nSparse Hypothesis Model + Next-Valve-Mask Selector\n(with Scheduled Row Scan Benchmark/Fallback)"]
        EXP["rowprobe/experiment.py\n288-Trial & Stress Suite Harness"]
    end

    subgraph Backends["Dual Hydraulic Execution Backends"]
        EPANET["Simulation Backend (rowprobe/hydraulics.py)\nOfficial EPA EPANET 2.2 via entoolkit"]
        BENCH["Hardware Bench Adapter (rowprobe/bench.py)\nPySerial Raw Telemetry + Stability Window Gate"]
    end

    subgraph Hardware["Field / Wet-Bench Hardware"]
        ESP["ESP32 Firmware (firmware/src/main.cpp)\n4 Branch Valve Drivers + Independent Pressure/Sensor/Heartbeat Shutoffs"]
    end

    WEB <--> SRV <--> DIAG
    EXP --> DIAG
    DIAG <-->|"Valve Mask → Header Flow & Pressure"| EPANET
    DIAG <-->|"Valve Mask → Measured Telemetry"| BENCH
    BENCH <-->|"Serial UART"| ESP
```

---

## Active Probing Data Flow

```mermaid
flowchart LR
    START["1. Start Diagnostic Audit"] --> MASK["2. Select Next Valve Mask\n(Group Subset of 4 Rows)"]
    MASK --> ACT["3. Actuate Branch Valves\n(EPANET or ESP32)"]
    ACT --> MEAS["4. Read Settled Header\nPressure & Aggregate Flow"]
    MEAS --> COMP["5. Compare vs Pressure-Corrected\nHealthy Commissioning Baseline"]
    COMP --> UPD["6. Update Sparse Fault\nHypothesis (Leak / Clog)"]
    UPD --> DONE{"Converged?"}
    DONE -->|"No"| MASK
    DONE -->|"Yes"| REP["7. Flag Faulty Rows &\nVerify Repair (2 Clean Passes)"]
```

---

## Benchmark Results (288 EPANET 2.2 Trials)

| On 48 Masked Leak + Blockage Trials | Total-Flow Baseline | Scheduled Row Scan | **RowProbe** |
| :--- | ---: | ---: | ---: |
| **Both rows & directions correct** | 0 / 48 | 48 / 48 | **48 / 48** |
| **Average modeled audit time** | 25.0 s | 125.0 s | **92.2 s (-26%)** |
| **Average modeled test water** | 0.447 L | 0.900 L | 1.075 L |
| **False flags (48 healthy trials)** | — | 0 / 48 | **0 / 48** |
| **Stress: Weaker dual-fault pairs** | — | 20 / 48 | **39 / 48** |
| **Stress: Higher flow noise pairs** | — | 47 / 48 | **46 / 48** |

> **Readiness Note (TRL Status):** Simulation outputs reproduce byte-for-byte from a clean clone, all 8 Python unit tests pass, and PlatformIO cross-compiles and links the firmware for `esp32dev` (`espressif32@6.12.0`). The physical wet bench is unassembled; actuator, calibration, and blinded wet-bench validation are pending for TRL 4.

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Hydraulic Simulation** | EPA EPANET 2.2 via `entoolkit 2.2.0`, Python, `numpy 2.5.5` |
| **Hardware & Firmware** | ESP32 (`esp32dev`), C++ (`firmware/src/main.cpp`), PlatformIO (`espressif32@6.12.0`), `pyserial 3.5` |
| **Simulation Lab UI** | Local Python HTTP server (`rowprobe/server.py`), Vanilla HTML/CSS/JS (`rowprobe/web/`) |
| **Verification** | `unittest` (`tests/test_rowprobe.py`, `tests/test_bench.py`), reproducible CSV/JSON evidence artifacts |

---

## Evidence & Repository Artifacts

| Artifact | Path |
| :--- | :--- |
| **Protocol & Aggregate Metrics** | [docs/evaluation.md](docs/evaluation.md), [results/summary.json](results/summary.json) |
| **Trial-Level Outputs & Stress Checks** | [results/trials.csv](results/trials.csv), [results/stress.json](results/stress.json), [results/demo.json](results/demo.json) |
| **Inspectable EPANET Network** | [results/rowprobe.inp](results/rowprobe.inp) |
| **Wet-Bench & ESP32 Firmware** | [bench/README.md](bench/README.md), [firmware/](firmware/) |

---

## Reproduce Simulation & Launch Lab

```bash
# 1. Create and activate virtual environment
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1  |  Linux/macOS: source .venv/bin/activate

# 2. Install pinned dependencies
python -m pip install -r requirements.txt

# 3. Run unit tests & reproduce the 288-trial EPANET benchmark
python -m unittest discover -s tests -v
python -m rowprobe.experiment

# 4. Launch the interactive loopback simulation lab
python -m rowprobe.server
```

Open `http://127.0.0.1:8765`, pick a fault scenario (e.g., A/C demo seed `149`), and step through live EPANET pressure, flow, valve masks, and diagnosis decisions.

---

## References

- [EPA EPANET](https://www.epa.gov/water-research/epanet) · [Open Water Analytics](https://github.com/OpenWaterAnalytics/EPANET) · [entoolkit](https://pypi.org/project/entoolkit/2.2.0/)
- [Singh et al. — Micro-irrigation adoption and failure modes in India](https://doi.org/10.1002/ird.70156)
- [de Camargo et al. — Clog-related changes in drip lateral hydraulics](https://doi.org/10.1007/s00271-013-0423-z)
- [IEEE Access — Active valve probing in water networks](https://doi.org/10.1109/ACCESS.2026.3728041)
- [Hunter ACC2 Flow Alarm Handling](https://www.hunterirrigation.com/en-metric/support/acc2-flow-alarm-handling)
