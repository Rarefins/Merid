from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from dataset_io import write_grayscale_png
from validate_outputs import read_png_ihdr
from thermal_physics import (
    Bandpass,
    BlackbodyBandLUT,
    at_sensor_radiance,
    atmospheric_transmission,
    band_radiance,
)
from thermal_sensor import SensorConfig, gaussian_blur, simulate_sensor


class ThermalPhysicsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bandpass = Bandpass()
        cls.lut = BlackbodyBandLUT(cls.bandpass)

    def test_band_radiance_is_monotonic_and_plausible(self) -> None:
        radiance = band_radiance(np.array([273.15, 300.0, 330.0]), self.bandpass)
        self.assertTrue(np.all(np.diff(radiance) > 0))
        self.assertGreater(radiance[1], 30.0)
        self.assertLess(radiance[1], 100.0)

    def test_lut_matches_direct_integration(self) -> None:
        temperatures = np.array([245.37, 273.15, 304.82, 347.91])
        expected = band_radiance(temperatures, self.bandpass)
        actual = self.lut.evaluate(temperatures)
        np.testing.assert_allclose(actual, expected, rtol=2e-7, atol=1e-8)
        recovered = self.lut.invert(actual)
        np.testing.assert_allclose(recovered, temperatures, atol=0.001)

    def test_radiance_equation_limit_cases(self) -> None:
        surface_k = np.array([290.0, 310.0])
        black_surface = at_sensor_radiance(
            surface_k, 1.0, 1.0, 280.0, 285.0, self.lut
        )
        np.testing.assert_allclose(black_surface, self.lut.evaluate(surface_k))

        perfect_reflector = at_sensor_radiance(
            surface_k, 0.0, 1.0, 280.0, 285.0, self.lut
        )
        np.testing.assert_allclose(perfect_reflector, self.lut.evaluate(280.0))

        opaque_atmosphere = at_sensor_radiance(
            surface_k, 0.95, 0.0, 280.0, 285.0, self.lut
        )
        np.testing.assert_allclose(opaque_atmosphere, self.lut.evaluate(285.0))

    def test_beer_lambert_transmission(self) -> None:
        values = atmospheric_transmission(np.array([0.0, 50.0, 100.0]), 0.001)
        self.assertAlmostEqual(values[0], 1.0)
        self.assertTrue(np.all(np.diff(values) < 0))
        self.assertAlmostEqual(values[-1], np.exp(-0.1), places=10)


class SensorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.lut = BlackbodyBandLUT()

    def test_gaussian_blur_preserves_energy(self) -> None:
        impulse = np.zeros((51, 51), dtype=np.float64)
        impulse[25, 25] = 1.0
        result = gaussian_blur(impulse, 1.1)
        self.assertAlmostEqual(float(result.sum()), 1.0, places=10)
        self.assertGreater(result[25, 25], result[25, 24])

    def test_sensor_is_reproducible(self) -> None:
        radiance = np.tile(self.lut.evaluate(np.linspace(285.0, 320.0, 64)), (48, 1))
        config = SensorConfig()
        first = simulate_sensor(radiance, self.lut, config, temporal_seed=123)
        second = simulate_sensor(radiance, self.lut, config, temporal_seed=123)
        np.testing.assert_array_equal(first["dn"], second["dn"])
        np.testing.assert_array_equal(first["display"], second["display"])
        third = simulate_sensor(radiance, self.lut, config, temporal_seed=124)
        self.assertFalse(np.array_equal(first["dn"], third["dn"]))

    def test_adc_range_and_display_type(self) -> None:
        radiance = np.tile(self.lut.evaluate(np.linspace(260.0, 350.0, 80)), (32, 1))
        result = simulate_sensor(radiance, self.lut, SensorConfig(), temporal_seed=9)
        self.assertEqual(result["dn"].dtype, np.uint16)
        self.assertLessEqual(int(result["dn"].max()), (1 << 14) - 1)
        self.assertEqual(result["display"].dtype, np.uint8)
        self.assertGreater(int(result["display"].max()), int(result["display"].min()))

    def test_png_writer_round_trip(self) -> None:
        arrays = [
            np.arange(35, dtype=np.uint8).reshape(5, 7),
            np.arange(35, dtype=np.uint16).reshape(5, 7) * 1000,
        ]
        with tempfile.TemporaryDirectory() as directory:
            for index, expected in enumerate(arrays):
                path = Path(directory) / f"test_{index}.png"
                write_grayscale_png(path, expected)
                actual = np.array(Image.open(path))
                np.testing.assert_array_equal(actual, expected)
                width, height, bit_depth, color_type, _, _, _ = read_png_ihdr(path)
                self.assertEqual((width, height), (expected.shape[1], expected.shape[0]))
                self.assertEqual(color_type, 0)
                self.assertEqual(bit_depth, 8 if expected.dtype == np.uint8 else 16)


if __name__ == "__main__":
    unittest.main()
