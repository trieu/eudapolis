"""Validated UAT forecasting agent."""

import hashlib
import json
import math
from pathlib import Path

from fastapi import HTTPException

MODEL_DIR = Path(__file__).resolve().parents[2] / "data" / "ml"
FEATURES = ["flood_severity", "recession_severity", "growth_per_decade", "decade",
            "flood_x_decade", "recession_x_decade"]
TARGETS = ["flood_severity", "recession_severity", "growth_per_decade"]
BOUNDS = [(0.0, 100.0), (0.0, 100.0), (-0.1, 0.2)]


def forecast_features(flood: float, recession: float, growth: float, decade: int) -> list[float]:
    """Build the feature vector shared by training and inference."""
    return [flood, recession, growth, decade, flood * decade, recession * decade]


class DefaultForecaster:
    """Load and execute a checked forecast model artifact."""

    def __init__(self, config):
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
                    or artifact["feature_contract"] != "eudapolis-forecast-v1"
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
        self.artifact = artifact
        self.model_id = artifact["model_id"]
        self.sha256 = config["sha256"]

    def predict(self, flood, recession, growth, decade):
        """Return bounded forecast quantiles for one decade."""
        inputs = forecast_features(flood, recession, growth, decade)
        if not all(math.isfinite(value) for value in inputs):
            raise HTTPException(422, "Forecast inputs must be finite")
        result = {}
        for index, target in enumerate(TARGETS):
            value = self.artifact["intercept"][index] + sum(
                weight * feature for weight, feature in zip(self.artifact["coefficients"][index], inputs)
            )
            lo, hi = BOUNDS[index]
            clamp = lambda number: max(lo, min(hi, number))
            result[target] = {"p10": clamp(value + self.artifact["residual_p10"][index]),
                              "p50": clamp(value),
                              "p90": clamp(value + self.artifact["residual_p90"][index])}
        return result
