"""Deterministic microbolometer-style degradation and display processing."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict

import numpy as np

from thermal_physics import BlackbodyBandLUT


@dataclass(frozen=True)
class SensorConfig:
    psf_sigma_px: float = 0.75
    netd_mk: float = 50.0
    gain_fpn_std: float = 0.0025
    column_fpn_std: float = 0.0010
    offset_fpn_mk: float = 18.0
    bad_pixel_fraction: float = 0.00015
    adc_bits: int = 14
    calibration_min_c: float = -20.0
    calibration_max_c: float = 80.0
    agc_low_percentile: float = 1.0
    agc_high_percentile: float = 99.0
    agc_gamma: float = 1.0
    polarity: str = "white_hot"
    reference_temperature_c: float = 30.0
    fpn_seed: int = 73129

    @classmethod
    def from_dict(cls, values: Dict[str, Any]) -> "SensorConfig":
        known = {field.name for field in cls.__dataclass_fields__.values()}
        unknown = set(values) - known
        if unknown:
            raise ValueError(f"unknown sensor configuration keys: {sorted(unknown)}")
        return cls(**values)

    def validate(self) -> None:
        if self.psf_sigma_px < 0:
            raise ValueError("psf_sigma_px cannot be negative")
        if self.netd_mk < 0 or self.offset_fpn_mk < 0:
            raise ValueError("noise values cannot be negative")
        if self.gain_fpn_std < 0 or self.column_fpn_std < 0:
            raise ValueError("FPN standard deviations cannot be negative")
        if not 0 <= self.bad_pixel_fraction < 1:
            raise ValueError("bad_pixel_fraction must be within [0, 1)")
        if not 8 <= self.adc_bits <= 16:
            raise ValueError("adc_bits must be between 8 and 16")
        if self.calibration_max_c <= self.calibration_min_c:
            raise ValueError("invalid calibration temperature range")
        if not 0 <= self.agc_low_percentile < self.agc_high_percentile <= 100:
            raise ValueError("invalid AGC percentiles")
        if self.agc_gamma <= 0:
            raise ValueError("agc_gamma must be positive")
        if self.polarity not in {"white_hot", "black_hot"}:
            raise ValueError("polarity must be white_hot or black_hot")

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _gaussian_kernel(sigma: float) -> np.ndarray:
    if sigma <= 0:
        return np.array([1.0], dtype=np.float64)
    radius = max(1, int(np.ceil(3.0 * sigma)))
    x = np.arange(-radius, radius + 1, dtype=np.float64)
    kernel = np.exp(-(x**2) / (2.0 * sigma**2))
    return kernel / kernel.sum()


def gaussian_blur(image: np.ndarray, sigma: float) -> np.ndarray:
    """Separable Gaussian blur implemented with NumPy for Blender portability."""
    source = np.asarray(image, dtype=np.float64)
    if source.ndim != 2:
        raise ValueError("gaussian_blur expects a 2-D image")
    kernel = _gaussian_kernel(sigma)
    if kernel.size == 1:
        return source.copy()
    radius = kernel.size // 2

    horizontal_pad = np.pad(source, ((0, 0), (radius, radius)), mode="reflect")
    horizontal = np.zeros_like(source)
    for index, weight in enumerate(kernel):
        horizontal += weight * horizontal_pad[:, index : index + source.shape[1]]

    vertical_pad = np.pad(horizontal, ((radius, radius), (0, 0)), mode="reflect")
    result = np.zeros_like(source)
    for index, weight in enumerate(kernel):
        result += weight * vertical_pad[index : index + source.shape[0], :]
    return result


def apply_global_agc(
    radiance: np.ndarray,
    low_percentile: float,
    high_percentile: float,
    gamma: float,
    polarity: str,
) -> tuple[np.ndarray, Dict[str, float]]:
    low, high = np.percentile(radiance, [low_percentile, high_percentile])
    if not np.isfinite(low) or not np.isfinite(high):
        raise ValueError("radiance contains non-finite values")
    if high <= low:
        high = low + max(abs(low) * 1e-6, 1e-12)
    normalized = np.clip((radiance - low) / (high - low), 0.0, 1.0)
    normalized = normalized ** (1.0 / gamma)
    if polarity == "black_hot":
        normalized = 1.0 - normalized
    display = np.rint(normalized * 255.0).astype(np.uint8)
    return display, {"low_radiance": float(low), "high_radiance": float(high)}


def simulate_sensor(
    ideal_radiance: np.ndarray,
    lut: BlackbodyBandLUT,
    config: SensorConfig,
    temporal_seed: int,
) -> Dict[str, Any]:
    """Apply optics, detector non-uniformity, temporal noise, ADC and AGC."""
    config.validate()
    source = np.asarray(ideal_radiance, dtype=np.float64)
    if source.ndim != 2 or not np.all(np.isfinite(source)) or np.any(source < 0):
        raise ValueError("ideal_radiance must be a finite non-negative 2-D array")

    blurred = gaussian_blur(source, config.psf_sigma_px)
    height, width = blurred.shape
    fpn_rng = np.random.default_rng(config.fpn_seed)
    temporal_rng = np.random.default_rng(temporal_seed)

    gain = 1.0 + fpn_rng.normal(0.0, config.gain_fpn_std, size=(height, width))
    column_gain = 1.0 + fpn_rng.normal(0.0, config.column_fpn_std, size=(1, width))

    reference_k = config.reference_temperature_c + 273.15
    radiance_per_k = lut.slope(reference_k)
    offset_sigma = radiance_per_k * config.offset_fpn_mk / 1000.0
    temporal_sigma = radiance_per_k * config.netd_mk / 1000.0
    offset = fpn_rng.normal(0.0, offset_sigma, size=(height, width))
    temporal = temporal_rng.normal(0.0, temporal_sigma, size=(height, width))
    noisy = np.maximum(0.0, blurred * gain * column_gain + offset + temporal)

    bad_pixel_mask = fpn_rng.random((height, width)) < config.bad_pixel_fraction
    if np.any(bad_pixel_mask):
        hot_or_cold = fpn_rng.random(np.count_nonzero(bad_pixel_mask)) >= 0.5
        noisy[bad_pixel_mask] = np.where(
            hot_or_cold,
            noisy.max(initial=0.0),
            noisy.min(initial=0.0),
        )

    calibration_low = float(lut.evaluate(config.calibration_min_c + 273.15))
    calibration_high = float(lut.evaluate(config.calibration_max_c + 273.15))
    adc_max = (1 << config.adc_bits) - 1
    normalized = np.clip(
        (noisy - calibration_low) / (calibration_high - calibration_low),
        0.0,
        1.0,
    )
    dn = np.rint(normalized * adc_max).astype(np.uint16)
    display, agc = apply_global_agc(
        noisy,
        config.agc_low_percentile,
        config.agc_high_percentile,
        config.agc_gamma,
        config.polarity,
    )

    metadata: Dict[str, Any] = {
        "config": config.to_dict(),
        "temporal_seed": int(temporal_seed),
        "radiance_per_kelvin_at_reference": float(radiance_per_k),
        "calibration_radiance": [calibration_low, calibration_high],
        "adc_max": adc_max,
        "bad_pixel_count": int(np.count_nonzero(bad_pixel_mask)),
        "agc": agc,
    }
    return {
        "blurred_radiance": blurred.astype(np.float32),
        "sensor_radiance": noisy.astype(np.float32),
        "dn": dn,
        "display": display,
        "bad_pixel_mask": bad_pixel_mask,
        "metadata": metadata,
    }
