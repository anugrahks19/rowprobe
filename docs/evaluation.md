# Evaluation protocol

Each method gets the same pressure and flow measurements for a given trial, valve pattern and repeat. The adaptive method sees aggregate sensor values and recorded calibration. Individual outlet and row flows are used for simulated ground truth and visualization. They are excluded from the controller input.

## Hydraulic model

OWA EPANET 2.2 solves an open/closed valve configuration to steady state. The model has a head source, an inlet, a common filter, a header, four gated 10–14 mm laterals and eight pressure-dependent outlets on each lateral. Head losses use Darcy–Weisbach. Healthy emitters are 1.85–2.2 L/h at 10 m head, with one nominal emitter rate per row. Leak discharge is added to an outlet at a selected junction. Clogging reduces emitter coefficients from the distal end. Both use a pressure exponent of 0.5. A filter restriction raises its loss coefficient. A numerical closed-link penalty is prevented from introducing unintended flow by disabling the downstream demands of closed branches.

## Evaluation design

- Seed 26401, 48 cases each for healthy, single leak, single blockage, filter restriction, low supply and a concurrent leak and blockage on distinct rows.
- Each trial draws a new layout with lengths 4–18 m and slopes from −0.22 to +0.22 m. Commissioning uses individual rows and the all-open response from healthy runs at three heads before injecting a fault.
- All branch deviations in the main benchmark are 8–12.5 L/h at 10 m. For the paired class, opposing deviations use the same nominal magnitude. The actual observed cancellation is governed by the model and sampled noise.
- Simulated flow noise standard deviation is randomly 0.35–0.85 L/h, pressure noise 0.016–0.042 m per transducer. Both are Gaussian and seeded by case, valve mask and repeat. The Bayesian policy uses a fixed commissioning noise parameter of 0.8 L/h in this experiment.
- The total-flow baseline uses the initial reading and common pressure checks. The scheduled scan reads each branch separately in a stable sequence. RowProbe maximizes the expected reduction in hypothesis uncertainty per probe. Every admissible active probe has the same modeled cost of 25 seconds. If confidence or coverage is insufficient, RowProbe fills in missing branch-specific tests.
- Exact counts require the correct shared fault class, or the complete row-and-direction vector for a branch fault. An uncertain result counts against exact accuracy. False flags are reported over healthy trials.
- Bench timing is modeled as 5 seconds for settling and 20 seconds for reading each valve group. Modeled test water is steady-state flow multiplied by the 25-second window. Physical startup delay, motion, transients, noise correlation, valve leakage and drainage need measurement.

The model can distinguish anomalies across different branches. Opposing faults in the same branch can produce the same aggregate signature, and deviations below noise require a physical spot check. Larger tests are needed to establish small-fault sensitivity, exact cause discrimination, field prevalence and seasonal value. The trial distribution is a diagnostic workload and does not estimate fault prevalence in farms.

Separate stress runs use the same seed with a different independent stream and 48 trials per group. The weak group uses a disturbance of 2.5–4.5 L/h per affected branch with 0.56 L/h sensor noise. The higher-noise group retains the regular fault magnitudes and draws flow noise between 1.4 and 2.2 L/h. The decision policies and their calibration noise settings stay fixed. See [stress.json](../results/stress.json) for the missed and exact counts.

## Reproduce

```text
python -m rowprobe.experiment --seed 26401 --per-case 48 --out results
```

Run a different seed with a new output directory if comparing uncertainty. The default demo uses a separate fixed seed for a repeatable presentation.
