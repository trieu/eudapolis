import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from backend.game_agents.forecast import DefaultForecaster, TARGETS
from backend.game_agents.train_default_model import (
    BENCHMARK_DATASET,
    BENCHMARK_MODEL,
    MODEL,
    train,
)


def load_forecaster(path: Path) -> DefaultForecaster:
    """Load a pinned model artifact through the production inference path."""
    data = path.read_bytes()
    artifact = json.loads(data)
    return DefaultForecaster({
        "model_id": artifact["model_id"],
        "model_file": path.name,
        "sha256": hashlib.sha256(data).hexdigest(),
    })


def test_default_model_improves_each_held_out_synthetic_target():
    old_model = load_forecaster(BENCHMARK_MODEL)
    new_model = load_forecaster(MODEL)
    errors = {name: [] for name in ("old", "new")}
    with BENCHMARK_DATASET.open(newline="", encoding="utf-8") as file:
        rows = [row for row in csv.DictReader(file) if int(row["scenario_id"]) >= 120]
    assert len(rows) == 400
    for row in rows:
        inputs = (
            float(row["weather_severity"]), float(row["recession_severity"]),
            float(row["growth_per_decade"]), int(row["decade"]),
        )
        expected = np.asarray([
            float(row["forecast_weather"]), float(row["forecast_recession"]), float(row["forecast_growth"])
        ])
        for name, model in (("old", old_model), ("new", new_model)):
            prediction = model.predict(*inputs)
            assert set(prediction) == set(TARGETS)
            for interval in prediction.values():
                assert set(interval) == {"p10", "p50", "p90"}
                assert interval["p10"] <= interval["p50"] <= interval["p90"]
            errors[name].append(np.abs(expected - [prediction[target]["p50"] for target in TARGETS]))
    old_mae = np.mean(errors["old"], axis=0)
    new_mae = np.mean(errors["new"], axis=0)
    assert np.all(new_mae < old_mae), (old_mae, new_mae)
    benchmark = json.loads(MODEL.read_text(encoding="utf-8"))["training"]["benchmark"]
    assert list(benchmark["baseline_mae"].values()) == pytest.approx(
        [old_mae[list(TARGETS).index(target)] for target in sorted(TARGETS)]
    )
    assert list(benchmark["candidate_mae"].values()) == pytest.approx(
        [new_mae[list(TARGETS).index(target)] for target in sorted(TARGETS)]
    )


def test_default_model_training_reproduces_published_parameters(tmp_path):
    output = tmp_path / "candidate.json"
    train(output)
    candidate = json.loads(output.read_text(encoding="utf-8"))
    published = json.loads(MODEL.read_text(encoding="utf-8"))
    assert candidate["training"]["train_rows"] == 12000
    assert candidate["training"]["calibration_rows"] == 4000
    assert candidate["training"]["benchmark"]["rows"] == 400
    assert candidate["training"]["benchmark"]["dataset_sha256"] == hashlib.sha256(
        BENCHMARK_DATASET.read_bytes()
    ).hexdigest()
    assert candidate["training"]["benchmark"]["baseline_model_sha256"] == hashlib.sha256(
        BENCHMARK_MODEL.read_bytes()
    ).hexdigest()
    for field in ("intercept", "coefficients", "residual_p10", "residual_p90"):
        assert np.asarray(candidate[field]) == pytest.approx(np.asarray(published[field]), rel=1e-8, abs=1e-10)
