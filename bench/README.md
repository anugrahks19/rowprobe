# Build and validate the four-row bench

**Status** · Build and wet trials pending. Use this procedure to generate physical validation evidence separately from the committed EPANET traces.

## Bill of materials and layout

| Count | Part | Selection and placement |
| ---: | --- | --- |
| 1 | 12 V water pump with 12 V certified adapter | Choose a pump that delivers at least 1.6 L/min at 100 kPa, with a continuously open bypass or relief path. Verify the curve at operating head. |
| 1 each | Pressure regulator, mechanical relief and reference gauge | Regulate near 90–98 kPa. Set physical relief below the lowest component rating and validate it independently. Match the actuator rating and verified pressure limits. |
| 4 | Normally closed 12 V branch valves | Direct-acting at zero differential, splash-protected, rated for the regulator and relief settings. Avoid pilot-operated valves that require more differential than the branch can provide. |
| 4 × 8 | Non-pressure-compensating 2 L/h emitters | Four 10–14 mm inner diameter short lines, eight matched outlets per row with end caps, accessible flush and defect fixtures. |
| 1 | Clean mesh filter and a reproducible restriction fixture | Accessible with paired upstream/downstream pressure taps. Use an adjustable removable restriction across the same pressure sensing locations for the filter trial. |
| 2 | 0–200 kPa, 5 V pressure transducers | 0.5–4.5 V output. Read through matched 2:1 dividers on ADS1115 A0/A1. |
| 1 each | ESP32 development board, ADS1115 and HX711 | Logic at 3.3 V. ADS1115 range ±4.096 V. Set 3.3 V I²C pullups and digitize each divided transducer individually. |
| 1 | 5 kg load cell with mounting plate, 3 L feed tank | Verify combined dry and loaded mass stays inside the calibrated capacity. Mount strain-free feed and return lines with slack. Put the pump on the fixed base. |
| 5 | 3.3 V-compatible MOSFET driver channels | Use flyback suppression sized for the pump and four valves, and gate pulldowns for the default off state. Never power a valve directly from an ESP32 pin. |
| 1 set | Fuse, physical pump cutoff, trays, terminal blocks, tubing, catch cups | Keep controls above and away from water. Isolate the 12 V actuator rail with the cutoff. House the electronics. Route all outlet discharge into independent catch cups. |

Hydraulic path is **weighed tank → pump → regulator → upstream tap → filter → downstream tap → manifold → A/B/C/D valves → outlets → catch cups**. The open bypass returns to the weighed tank via a supported air-gapped return. The separate outlet catch cups stay off the weighed platform. Prime and purge with the mechanical bypass available, then let the tank and tubing settle. In this configuration, load-cell mass loss measures total outlet discharge. Refill between trials before approaching the pump's safe intake level.

Electronics ground is common on the low-voltage side. Use the driver's rated input wiring and a common signal reference, with the USB cable disconnected during wiring. The ADS1115 supply and HX711 digital output must be 3.3 V compatible. Connect the divider using matched 1% resistors and verify the voltage and ground before connecting the ADC. Check the individual module pinouts.

| Signal | ESP32 |
| --- | --- |
| Valve A/B/C/D drivers | GPIO 25 / 26 / 27 / 32 |
| Pump driver | GPIO 33 |
| ADS1115 SDA/SCL | GPIO 21 / 22 |
| HX711 DOUT/SCK | GPIO 19 / 18 |

## Bench sequence and release checks

1. **Build and verify firmware.** Run `pio run -d firmware` with PlatformIO. Inspect logic with a meter or LEDs while 12 V loads are disconnected. Confirm startup, reboot and STOP keep pump and valve outputs low. With the approved low-voltage supply isolated from water, verify the cutoff independently removes actuator power.
2. **Calibrate the instruments.** With the controller disarmed, use `sample` at atmospheric pressure and at a reference gauge pressure between 60 and 110 kPa. Pressure samples are in counts. In the calibration file enter kPa as the two channels' reference value. Tare the empty tank, add a known mass, enter its grams in the mass calibration, and check an independent mass and a midrange pressure. Record residuals. A second point must differ by at least 100 counts. Use a mechanical gauge to establish a conservative safe trip before arming.
3. **Commission clean flow.** Match and label all four rows, then commission at the regulated setpoint. Repeat at a safe second pressure and record deviation of the pressure-normalized baselines. Use a separate catch-cup scale to verify every row and the header total in a timed collection. Require each healthy branch at 10 m equivalent to fall within 12–20 L/h, pooled repeatability within 1.2 L/h and catch-cup agreement within 1.5 L/h for the bench's 8 L/h minimum tested deviation. Fix the rig and recommission if a gate fails.
4. **Verify shutoffs with a supervised primed rig.** Demonstrate STOP, serial loss, sensor disconnection and physical actuator cutoff independently. Trigger the pressure watchdog by lowering its trip below a verified regulated setpoint, with mechanical pressure held inside hardware limits. Observe pump power directly. Check pump off and valves closed after each fault. Record the trip cause, elapsed time to power removal and valve response. Keep the bypass open. Dry-run code tests and ESP32 compilation provide separate evidence.
5. **Run 24 blinded trials.** Use four per class in `trial-plan.csv`. A fixture operator shuffles the conditions, replaces the template IDs with private random IDs and holds the mapping until audit logs are locked. The controller operator sees only the random IDs. Capture per-row reference collection and upstream/downstream gauge readings. Use separate clean baseline measurements for the same head. For a paired case, adjust the leak and blocked emitters for opposite branch deviations of at least 8 L/h while the all-open residual stays within the passive alarm threshold. Preserve both raw captures and the score sheet. Follow this screening set with at least 20 additional masked trials before drawing quantitative laboratory conclusions.
6. **Verify repair and publish measurements.** Recheck one defective row before repair, after each attempted repair and after both repairs. Require two consecutive measurements within the calibrated band, healthy shared pressure and no misclear on the unrepaired row. Rerun the same fixture under the scheduled scan with randomized method order for a paired comparison. Report exact diagnoses, failures, abstentions, incorrect row flags, time and measured water. A matched set of wet logs, reference measurements, interlock outcomes and photographs is the evidence for a laboratory TRL claim.

For the loopback video and submission, keep fault injection details labeled as simulated until the corresponding wet result exists.

## Supervised bench commands

Use a local copy of `bench/calibration.example.json` and enter bench measurements. The template deliberately contains invalid calibration coefficients. Start with the pump actuator power cut for `sample`. Flash the ESP32 only after confirming the board, port, and pin plan.

```text
python -m rowprobe.bench sample --port COM5 --log bench/runs/zero.jsonl
python -m rowprobe.bench commission --port COM5 --config bench/calibration.local.json --log bench/runs/commission.jsonl --confirm-wet-rig
python -m rowprobe.bench audit --port COM5 --config bench/calibration.local.json --log bench/runs/WP-01-adaptive.jsonl --trial WP-01 --confirm-wet-rig
python -m rowprobe.bench audit --method sequential --port COM5 --config bench/calibration.local.json --log bench/runs/WP-01-sequential.jsonl --trial WP-01 --confirm-wet-rig
python -m rowprobe.bench verify --row A --port COM5 --config bench/calibration.local.json --log bench/runs/WP-01-repair-a.jsonl --trial WP-01 --confirm-wet-rig
```

The firmware begins disarmed, trips on pressure or stale readings, stops the pump during mask changes, and shuts down if a valid reading or command has not arrived for 1.8 seconds. The mechanical relief and physical rail cutoff are separate safeguards. Retain an operator at the rig. Deploying into field irrigation requires a separate integration review, rated valves and a flow meter sized for the single-branch operating range.
