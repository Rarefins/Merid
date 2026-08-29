"""Band-integrated long-wave infrared radiometry.

All radiance values use SI units: W / (m^2 sr), integrated over the configured
spectral band. Temperatures passed to this module are Kelvin.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np


PLANCK_H = 6.62607015e-34
LIGHT_C = 299792458.0
BOLTZMANN_K = 1.380649e-23


@dataclass(frozen=True)
class Bandpass:
    wavelength_min_um: float = 8.0
    wavelength_max_um: float = 14.0
    samples: int = 241

    def wavelengths_m(self) -> np.ndarray:
        if self.wavelength_min_um <= 0:
            raise ValueError("wavelength_min_um must be positive")
        if self.wavelength_max_um <= self.wavelength_min_um:
            raise ValueError("wavelength_max_um must exceed wavelength_min_um")
        if self.samples < 3:
            raise ValueError("samples must be at least 3")
        return np.linspace(
            self.wavelength_min_um * 1e-6,
            self.wavelength_max_um * 1e-6,
            self.samples,
            dtype=np.float64,
        )


def planck_spectral_radiance(
    wavelength_m: np.ndarray,
    temperature_k: np.ndarray,
) -> np.ndarray:
    """Return Planck spectral radiance in W / (m^2 sr m)."""
    wavelength = np.asarray(wavelength_m, dtype=np.float64)
    temperature = np.asarray(temperature_k, dtype=np.float64)
    if np.any(wavelength <= 0):
        raise ValueError("wavelength must be positive")
    if np.any(temperature <= 0):
        raise ValueError("temperature must be positive")

    exponent = PLANCK_H * LIGHT_C / (wavelength * BOLTZMANN_K * temperature)
    numerator = 2.0 * PLANCK_H * LIGHT_C**2 / wavelength**5
    return numerator / np.expm1(exponent)


def band_radiance(
    temperature_k: np.ndarray | float,
    bandpass: Bandpass = Bandpass(),
    spectral_response: Optional[np.ndarray] = None,
) -> np.ndarray:
    """Integrate blackbody radiance over a spectral response.

    ``spectral_response`` is dimensionless and sampled at the wavelengths
    returned by ``bandpass.wavelengths_m()``. A top-hat response is used when
    it is omitted.
    """
    temperature = np.asarray(temperature_k, dtype=np.float64)
    if np.any(temperature <= 0):
        raise ValueError("temperature must be positive")

    wavelengths = bandpass.wavelengths_m()
    if spectral_response is None:
        response = np.ones_like(wavelengths)
    else:
        response = np.asarray(spectral_response, dtype=np.float64)
        if response.shape != wavelengths.shape:
            raise ValueError("spectral_response shape does not match bandpass")
        if np.any(response < 0) or not np.any(response > 0):
            raise ValueError("spectral_response must contain non-negative energy")

    expanded_t = np.expand_dims(temperature, axis=-1)
    spectral = planck_spectral_radiance(wavelengths, expanded_t)
    integrate = getattr(np, 'trapezoid', None)
    if integrate is None:
        integrate = np.trapz
    return integrate(spectral * response, wavelengths, axis=-1)


class BlackbodyBandLUT:
    """Fast, monotonic temperature/radiance conversion for image arrays."""

    def __init__(
        self,
        bandpass: Bandpass = Bandpass(),
        min_temperature_k: float = 180.0,
        max_temperature_k: float = 450.0,
        step_k: float = 0.025,
    ) -> None:
        if min_temperature_k <= 0 or max_temperature_k <= min_temperature_k:
            raise ValueError("invalid LUT temperature range")
        if step_k <= 0:
            raise ValueError("step_k must be positive")
        self.bandpass = bandpass
        self.temperature_k = np.arange(
            min_temperature_k,
            max_temperature_k + step_k * 0.5,
            step_k,
            dtype=np.float64,
        )
        self.radiance = band_radiance(self.temperature_k, bandpass)

    def evaluate(self, temperature_k: np.ndarray | float) -> np.ndarray:
        temperature = np.asarray(temperature_k, dtype=np.float64)
        if np.any(temperature < self.temperature_k[0]) or np.any(
            temperature > self.temperature_k[-1]
        ):
            raise ValueError(
                "temperature outside LUT range "
                f"[{self.temperature_k[0]}, {self.temperature_k[-1]}] K"
            )
        return np.interp(temperature, self.temperature_k, self.radiance)

    def invert(self, radiance: np.ndarray | float) -> np.ndarray:
        values = np.asarray(radiance, dtype=np.float64)
        clipped = np.clip(values, self.radiance[0], self.radiance[-1])
        return np.interp(clipped, self.radiance, self.temperature_k)

    def slope(self, temperature_k: float, delta_k: float = 0.05) -> float:
        if delta_k <= 0:
            raise ValueError("delta_k must be positive")
        lo = float(self.evaluate(temperature_k - delta_k))
        hi = float(self.evaluate(temperature_k + delta_k))
        return (hi - lo) / (2.0 * delta_k)


def atmospheric_transmission(
    distance_m: np.ndarray | float,
    extinction_per_m: float,
    minimum: float = 0.02,
) -> np.ndarray:
    """Beer-Lambert approximation for band-averaged atmospheric transmission."""
    distance = np.asarray(distance_m, dtype=np.float64)
    if np.any(distance < 0):
        raise ValueError("distance_m cannot be negative")
    if extinction_per_m < 0:
        raise ValueError("extinction_per_m cannot be negative")
    if not 0 <= minimum <= 1:
        raise ValueError("minimum must be within [0, 1]")
    return np.clip(np.exp(-extinction_per_m * distance), minimum, 1.0)


def at_sensor_radiance(
    surface_temperature_k: np.ndarray | float,
    emissivity: np.ndarray | float,
    transmission: np.ndarray | float,
    reflected_temperature_k: float,
    atmospheric_temperature_k: float,
    lut: BlackbodyBandLUT,
) -> np.ndarray:
    """Compute opaque-surface radiance arriving at the sensor.

    L_sensor = tau * [epsilon * B(T_surface)
                      + (1 - epsilon) * B(T_reflected)]
               + (1 - tau) * B(T_atmosphere)

    This is a band-averaged, non-scattering approximation. It is intentionally
    explicit so later calibration can replace transmission or path radiance
    without changing the Blender scene representation.
    """
    temperature = np.asarray(surface_temperature_k, dtype=np.float64)
    epsilon = np.asarray(emissivity, dtype=np.float64)
    tau = np.asarray(transmission, dtype=np.float64)
    if np.any((epsilon < 0) | (epsilon > 1)):
        raise ValueError("emissivity must be within [0, 1]")
    if np.any((tau < 0) | (tau > 1)):
        raise ValueError("transmission must be within [0, 1]")

    emitted = epsilon * lut.evaluate(temperature)
    reflected = (1.0 - epsilon) * float(lut.evaluate(reflected_temperature_k))
    path = (1.0 - tau) * float(lut.evaluate(atmospheric_temperature_k))
    return tau * (emitted + reflected) + path


def celsius_to_kelvin(temperature_c: np.ndarray | float) -> np.ndarray:
    return np.asarray(temperature_c, dtype=np.float64) + 273.15


def kelvin_to_celsius(temperature_k: np.ndarray | float) -> np.ndarray:
    return np.asarray(temperature_k, dtype=np.float64) - 273.15
