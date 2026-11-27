import unittest

from rowprobe.bench import InstrumentCalibration, Sample, Scale, estimate


class BenchEstimatorTests(unittest.TestCase):
    def setUp(self):
        self.sensors = InstrumentCalibration(
            Scale(100, 10100, 1000), Scale(2000, 8400, 80), Scale(2000, 8400, 80), 110
        )

    def test_known_mass_slope(self):
        mass = self.sensors.mass
        raw = [Sample(i * 250, 1, 9700, 9640, mass.encode(1840 - 16 / 3.6 * i / 4))
               for i in range(81)]
        result = estimate(1, raw[0], raw, self.sensors, 25)
        self.assertAlmostEqual(result.flow_lph, 16, delta=0.05)
        self.assertAlmostEqual(result.liters, 0.0889, delta=0.001)

    def test_mask_or_pressure_excursion_fails(self):
        mass = self.sensors.mass
        for mask, pressure in ((2, 9640), (1, 7200)):
            raw = [Sample(i * 250, 1, 9700, 9640, mass.encode(1800 - i)) for i in range(81)]
            raw[35] = Sample(8750, mask, 9700, pressure, raw[35].mass_counts)
            with self.assertRaises(ValueError):
                estimate(1, raw[0], raw, self.sensors, 25)

    def test_invalid_calibration_rejected(self):
        with self.assertRaises(ValueError):
            Scale(100, 100, 1000)
