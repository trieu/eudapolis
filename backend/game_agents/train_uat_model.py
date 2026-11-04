"""Generate synthetic UAT scenarios and train the versioned development forecaster."""

import csv
import hashlib
import json
import random
from pathlib import Path

import numpy as np
from sklearn.linear_model import LinearRegression

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "ml"
DATASET = DATA_DIR / "synthetic_forecasts_v1.csv"
MODEL = DATA_DIR / "uat_forecaster_v1.json"
FEATURES = ["weather_severity", "recession_severity", "growth_per_decade", "decade",
            "weather_x_decade", "recession_x_decade"]
TARGETS = ["weather_severity", "recession_severity", "growth_per_decade"]


def features(weather, recession, growth, decade):
    """Build the forecast model feature vector."""
    return [weather, recession, growth, decade, weather * decade, recession * decade]


def generate_dataset():
    """Generate deterministic synthetic forecast training data."""
    randomizer = random.Random(20261030)
    with DATASET.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["scenario_id", "decade", "weather_severity", "recession_severity",
                         "growth_per_decade", "forecast_weather", "forecast_recession", "forecast_growth"])
        for scenario in range(160):
            weather = randomizer.uniform(10, 70)
            recession = randomizer.uniform(10, 70)
            growth = randomizer.uniform(0.01, 0.09)
            for decade in range(1, 11):
                writer.writerow([
                    scenario, decade, f"{weather:.6f}", f"{recession:.6f}", f"{growth:.8f}",
                    f"{weather * (1 + 0.012 * decade) + randomizer.gauss(0, 0.25):.6f}",
                    f"{recession * (1 + 0.008 * decade) + randomizer.gauss(0, 0.25):.6f}",
                    f"{growth - recession * decade * 0.00001 + randomizer.gauss(0, 0.0001):.8f}",
                ])


def train():
    """Train and validate the synthetic UAT forecast model."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    generate_dataset()
    with DATASET.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    train_rows = [r for r in rows if int(r["scenario_id"]) < 120 and int(r["decade"]) <= 7]
    test_rows = [r for r in rows if int(r["scenario_id"]) >= 120 and int(r["decade"]) >= 8]

    def arrays(data):
        """Convert dataset rows into model matrices."""
        x = [features(float(r["weather_severity"]), float(r["recession_severity"]),
                      float(r["growth_per_decade"]), int(r["decade"])) for r in data]
        y = [[float(r["forecast_weather"]), float(r["forecast_recession"]), float(r["forecast_growth"])] for r in data]
        return np.asarray(x), np.asarray(y)

    train_x, train_y = arrays(train_rows)
    test_x, test_y = arrays(test_rows)
    model = LinearRegression().fit(train_x, train_y)
    residuals = test_y - model.predict(test_x)
    errors = np.abs(residuals)
    mae = errors.mean(axis=0)
    if not (mae[0] < 0.5 and mae[1] < 0.5 and mae[2] < 0.0002):
        raise RuntimeError(f"Synthetic holdout MAE exceeded limits: {mae.tolist()}")
    artifact = {
        "model_id": "uat-synthetic-forecast-v1",
        "feature_contract": "eudapolis-forecast-v2",
        "features": FEATURES,
        "targets": TARGETS,
        "intercept": model.intercept_.tolist(),
        "coefficients": model.coef_.tolist(),
        "residual_p10": np.quantile(residuals, 0.1, axis=0).tolist(),
        "residual_p90": np.quantile(residuals, 0.9, axis=0).tolist(),
        "training": {
            "kind": "synthetic", "seed": 20261030,
            "dataset_sha256": hashlib.sha256(DATASET.read_bytes()).hexdigest(),
            "train_rows": len(train_rows), "test_rows": len(test_rows),
            "split": "train scenarios 0-119 years 10-70; test scenarios 120-159 years 80-100",
            "holdout_mae": dict(zip(TARGETS, mae.tolist())),
            "warning": "Synthetic development data; not a real-world forecast.",
        },
    }
    MODEL.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Generated {DATASET} and {MODEL}; holdout MAE: {mae.tolist()}")


if __name__ == "__main__":
    train()
