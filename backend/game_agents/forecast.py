"""Validated UAT forecasting agent."""

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from backend.utils.logging_utils import get_logger

logger = get_logger(__name__)

MODEL_DIR = Path(__file__).resolve().parents[2] / "data" / "ml"
WEATHER_CATALOG = MODEL_DIR.parent / "seed" / "edp_weather_data.csv"
FEATURES = ["weather_severity", "recession_severity", "growth_per_decade", "decade",
            "weather_x_decade", "recession_x_decade"]
TARGETS = ["weather_severity", "recession_severity", "growth_per_decade"]
BOUNDS = [(0.0, 100.0), (0.0, 100.0), (-0.1, 0.2)]
HISTORICAL_BOUNDS = [(0.0, 100.0), (0.0, 100.0), (-0.2, 0.3)]


@dataclass(frozen=True, slots=True)
class _ForecastParameters:
    """Immutable numeric parameters validated once when a model is loaded."""

    intercept: tuple[float, ...]
    coefficients: tuple[tuple[float, ...], ...]
    residual_p10: tuple[float, ...]
    residual_p90: tuple[float, ...]


def forecast_features(weather: float, recession: float, growth: float, decade: int) -> list[float]:
    """Build the feature vector shared by training and inference."""
    return [weather, recession, growth, decade, weather * decade, recession * decade]


class DefaultForecaster:
    """Load and execute a checked forecast model artifact."""

    def __init__(self, config: dict[str, Any]) -> None:
        """Validate the configured model and load its artifact."""
        if not isinstance(config, dict):
            raise HTTPException(503, "Invalid forecast model configuration")
        filename = config.get("model_file")
        if not isinstance(filename, str) or Path(filename).name != filename or not filename.endswith(".json"):
            raise HTTPException(503, "Invalid forecast model reference")
        try:
            data = (MODEL_DIR / filename).read_bytes()
        except OSError as error:
            raise HTTPException(503, "Forecast model is unavailable") from error
        if hashlib.sha256(data).hexdigest() != config.get("sha256"):
            raise HTTPException(503, "Forecast model checksum mismatch")
        try:
            artifact = json.loads(data)
            if (artifact["model_id"] != config["model_id"]
                    or artifact["feature_contract"] not in (
                        "eudapolis-forecast-v2",
                        "eudapolis-forecast-v3",
                    )
                    or artifact["features"] != FEATURES or artifact["targets"] != TARGETS
                    or len(artifact["intercept"]) != 3 or len(artifact["coefficients"]) != 3
                    or any(len(row) != len(FEATURES) for row in artifact["coefficients"])
                    or len(artifact["residual_p10"]) != 3 or len(artifact["residual_p90"]) != 3):
                raise ValueError("Invalid model contract")
            numbers = (artifact["intercept"] + artifact["residual_p10"] + artifact["residual_p90"]
                       + [value for row in artifact["coefficients"] for value in row])
            if not all(isinstance(value, (int, float)) and math.isfinite(value) for value in numbers):
                raise ValueError("Invalid model parameters")
            if any(lo > 0 or hi < 0 for lo, hi in zip(artifact["residual_p10"], artifact["residual_p90"])):
                raise ValueError("Invalid uncertainty interval")
        except (ValueError, KeyError, TypeError, UnicodeDecodeError) as error:
            raise HTTPException(503, "Invalid forecast model artifact") from error
        if artifact["feature_contract"] == "eudapolis-forecast-v3":
            try:
                catalog_data = WEATHER_CATALOG.read_bytes()
            except OSError as error:
                raise HTTPException(503, "Weather forecast catalog is unavailable") from error
            if hashlib.sha256(catalog_data).hexdigest() != artifact.get("weather_catalog_sha256"):
                raise HTTPException(503, "Weather forecast catalog checksum mismatch")
        self.artifact = artifact
        self.output_bounds = (
            HISTORICAL_BOUNDS
            if artifact["feature_contract"] == "eudapolis-forecast-v3"
            else BOUNDS
        )
        self._parameters = _ForecastParameters(
            intercept=tuple(float(value) for value in artifact["intercept"]),
            coefficients=tuple(
                tuple(float(value) for value in row)
                for row in artifact["coefficients"]
            ),
            residual_p10=tuple(float(value) for value in artifact["residual_p10"]),
            residual_p90=tuple(float(value) for value in artifact["residual_p90"]),
        )
        self.model_id = artifact["model_id"]
        self.sha256 = config["sha256"]
        logger.info("Loaded forecast model model_id=%s", self.model_id)

    def predict(
        self,
        weather: float,
        recession: float,
        growth: float,
        decade: int,
    ) -> dict[str, dict[str, float]]:
        """Return bounded forecast quantiles for one decade."""
        raw_inputs = (weather, recession, growth)
        if (
            not isinstance(decade, int)
            or isinstance(decade, bool)
            or any(
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or not math.isfinite(value)
                for value in raw_inputs
            )
        ):
            raise HTTPException(422, "Forecast inputs must be finite")
        inputs = forecast_features(weather, recession, growth, decade)
        if not all(math.isfinite(value) for value in inputs):
            raise HTTPException(422, "Forecast inputs must be finite")
        result = {}
        for index, target in enumerate(TARGETS):
            value = self._parameters.intercept[index] + sum(
                weight * feature
                for weight, feature in zip(self._parameters.coefficients[index], inputs)
            )
            lo, hi = self.output_bounds[index]
            result[target] = {
                "p10": max(lo, min(hi, value + self._parameters.residual_p10[index])),
                "p50": max(lo, min(hi, value)),
                "p90": max(lo, min(hi, value + self._parameters.residual_p90[index])),
            }
        return result
