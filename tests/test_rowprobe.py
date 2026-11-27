import unittest

from rowprobe.diagnosis import ALL_OPEN, adaptive, passive, verify_repair
from rowprobe.experiment import benchmark, demo
from rowprobe.hydraulics import HydraulicRig, Layout, Scenario


class RowProbeTests(unittest.TestCase):
    def test_steady_state_and_closed_rows(self):
        with HydraulicRig(Layout()) as rig:
            rig.configure(Scenario("healthy"))
            reading, rows = rig.solve(1)
            self.assertAlmostEqual(reading.flow_lph, sum(rows), delta=0.015)
            self.assertTrue(15 < rows[0] < 17)
            self.assertEqual(rows[1:], (0, 0, 0))
            reading, _ = rig.solve(ALL_OPEN)
            self.assertTrue(62 < reading.flow_lph < 66)

    def test_any_distinct_masked_pair(self):
        with HydraulicRig(Layout()) as rig:
            calibration = rig.commission()
            for excess in range(4):
                for deficit in range(4):
                    if excess == deficit:
                        continue
                    with self.subTest(excess=excess, deficit=deficit):
                        scenario = Scenario("masked", excess_row=excess, excess_lph=8,
                                            deficit_row=deficit, deficit_lph=8)
                        probe, _ = rig.probe(scenario, 12, 0, 0)
                        self.assertEqual(passive(probe, calibration).status, "healthy")
                        self.assertEqual(adaptive(probe, calibration).signs, scenario.signs)

    def test_shared_faults_and_verified_repairs(self):
        self.assertEqual(demo("filter_restriction")["results"]["adaptive"]["status"], "filter_restriction")
        self.assertEqual(demo("low_supply")["results"]["adaptive"]["status"], "low_supply")
        self.assertEqual([cycle["verified"] for cycle in demo()["repair_cycles"]], [False, True, True])

    def test_filter_block_prevents_verification(self):
        with HydraulicRig(Layout()) as rig:
            calibration = rig.commission()
            probe, _ = rig.probe(Scenario("low_supply", 5.7), 12)
            self.assertFalse(verify_repair(probe, calibration, 0)[0])

    def test_benchmark_is_reproducible(self):
        summary, rows = benchmark(2, 26401)
        self.assertEqual(summary["trials"], 12)
        self.assertEqual(len(rows), 36)
        self.assertEqual(benchmark(2, 26401), (summary, rows))


if __name__ == "__main__":
    unittest.main()
