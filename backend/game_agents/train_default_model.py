"""Train the versioned default forecaster on independent synthetic scenarios."""

import csv
import hashlib
import json
import random
from pathlib import Path

import numpy as np
from sklearn.linear_model import LinearRegression

from backend.game_agents.forecast import FEATURES, TARGETS, forecast_features


DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "ml"
MODEL = DATA_DIR / "default_forecaster_v2.json"
BENCHMARK_DATASET = DATA_DIR / "synthetic_forecasts_v1.csv"
BENCHMARK_MODEL = DATA_DIR / "uat_forecaster_v1.json"
SYNTHETIC_SEED = 20261031
TRAIN_SCENARIOS = 1200
CALIBRATION_SCENARIOS = 400
DECADES = 10


def generate_scenarios(seed: int, count: int) -> tuple[np.ndarray, np.ndarray]:
    """Generate independent synthetic scenarios using the existing UAT equations."""
    generator = random.Random(seed)
    features, targets = [], []
    for _ in range(count):
        weather = generator.uniform(10, 70)
        recession = generator.uniform(10, 70)
        growth = generator.uniform(0.01, 0.09)
        for decade in range(1, DECADES + 1):
            features.append(forecast_features(weather, recession, growth, decade))
            targets.append([
                weather * (1 + 0.012 * decade) + generator.gauss(0, 0.25),
                recession * (1 + 0.008 * decade) + generator.gauss(0, 0.25),
                growth - recession * decade * 0.00001 + generator.gauss(0, 0.0001),
            ])
    return np.asarray(features), np.asarray(targets)


def load_benchmark() -> tuple[np.ndarray, np.ndarray]:
    """Load v1's previously held-out synthetic scenarios across all decades."""
    with BENCHMARK_DATASET.open(newline="", encoding="utf-8") as file:
        rows = [row for row in csv.DictReader(file) if int(row["scenario_id"]) >= 120]
    features = [
        forecast_features(float(row["weather_severity"]), float(row["recession_severity"]),
                          float(row["growth_per_decade"]), int(row["decade"]))
        for row in rows
    ]
    targets = [
        [float(row["forecast_weather"]), float(row["forecast_recession"]), float(row["forecast_growth"])]
        for row in rows
    ]
    return np.asarray(features), np.asarray(targets)


def train(output_path: Path = MODEL) -> None:
    """Train and evaluate a synthetic model without changing the pinned v1 artifact."""
    x, y = generate_scenarios(SYNTHETIC_SEED, TRAIN_SCENARIOS + CALIBRATION_SCENARIOS)
    split = TRAIN_SCENARIOS * DECADES
    model = LinearRegression().fit(x[:split], y[:split])
    residuals = y[split:] - model.predict(x[split:])
    benchmark_x, benchmark_y = load_benchmark()
    previous = json.loads(BENCHMARK_MODEL.read_text(encoding="utf-8"))
    previous_prediction = benchmark_x @ np.asarray(previous["coefficients"]).T + previous["intercept"]
    previous_mae = np.abs(benchmark_y - previous_prediction).mean(axis=0)
    candidate_mae = np.abs(benchmark_y - model.predict(benchmark_x)).mean(axis=0)
    if not np.all(candidate_mae < previous_mae):
        raise RuntimeError("The candidate did not improve every synthetic benchmark MAE")
    artifact = {
        "model_id": "default-synthetic-forecast-v2",
        "feature_contract": "eudapolis-forecast-v2",
        "features": FEATURES,
        "targets": TARGETS,
        "intercept": np.asarray(model.intercept_).tolist(),
        "coefficients": np.asarray(model.coef_).tolist(),
        "residual_p10": np.asarray(np.quantile(residuals, 0.1, axis=0)).tolist(),
        "residual_p90": np.asarray(np.quantile(residuals, 0.9, axis=0)).tolist(),
        "training": {
            "kind": "synthetic",
            "seed": SYNTHETIC_SEED,
            "train_scenarios": TRAIN_SCENARIOS,
            "train_rows": split,
            "calibration_scenarios": CALIBRATION_SCENARIOS,
            "calibration_rows": len(residuals),
            "benchmark": {
                "dataset": BENCHMARK_DATASET.name,
                "dataset_sha256": hashlib.sha256(BENCHMARK_DATASET.read_bytes()).hexdigest(),
                "scenarios": "120-159",
                "decades": "1-10",
                "rows": len(benchmark_y),
                "baseline_model": previous["model_id"],
                "baseline_model_sha256": hashlib.sha256(BENCHMARK_MODEL.read_bytes()).hexdigest(),
                "baseline_mae": dict(zip(TARGETS, previous_mae.tolist())),
                "candidate_mae": dict(zip(TARGETS, candidate_mae.tolist())),
            },
            "warning": "Synthetic development data; not a real-world forecast.",
        },
    }
    output_path.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Generated {output_path}; synthetic benchmark MAE: {candidate_mae.tolist()}")


if __name__ == "__main__":
    train()
