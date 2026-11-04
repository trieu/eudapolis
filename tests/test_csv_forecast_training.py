import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from backend.game_agents import forecast
from backend.game_agents.train_from_csv import CsvForecastTrainer


SAMPLE = Path(__file__).resolve().parents[1] / "docs" / "forecast_training_sample.csv"


def write_rows(path, rows):
    """Write test rows using the sample's CSV contract."""
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


@pytest.fixture
def sample_rows():
    with SAMPLE.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def test_sample_requires_explicit_synthetic_opt_in(tmp_path):
    with pytest.raises(ValueError, match="synthetic data requires"):
        CsvForecastTrainer(SAMPLE, "sample-v1").train(tmp_path / "model.json")
    assert not (tmp_path / "model.json").exists()


def test_training_produces_loadable_artifact_without_overwriting(tmp_path, monkeypatch):
    output = tmp_path / "model.json"
    result = CsvForecastTrainer(SAMPLE, "sample-v1", allow_synthetic=True).train(output)
    assert result["training"]["kind"] == "synthetic"
    assert result["training"]["region_ids"] == ["example-region"]
    assert result["training"]["split_rows"] == {"train": 10, "calibration": 2, "test": 2}
    assert result["training"]["dataset_sha256"] == hashlib.sha256(SAMPLE.read_bytes()).hexdigest()
    assert set(result["training"]["test_mae"]) == set(forecast.TARGETS)
    monkeypatch.setattr(forecast, "MODEL_DIR", tmp_path)
    model = forecast.DefaultForecaster({
        "model_id": "sample-v1", "model_file": output.name,
        "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
    })
    for prediction in model.predict(35, 20, 0.05, 1).values():
        assert prediction["p10"] <= prediction["p50"] <= prediction["p90"]
    contents = output.read_bytes()
    with pytest.raises(FileExistsError):
        CsvForecastTrainer(SAMPLE, "sample-v1", allow_synthetic=True).train(output)
    assert output.read_bytes() == contents


def test_observed_data_is_recorded_as_observed(tmp_path, sample_rows):
    for row in sample_rows:
        row["data_kind"] = "observed"
    source = tmp_path / "observations.csv"
    write_rows(source, sample_rows)
    result = CsvForecastTrainer(source, "observed-v1").train(tmp_path / "model.json")
    assert result["training"]["kind"] == "observed"
    assert json.loads((tmp_path / "model.json").read_text())["training"]["kind"] == "observed"


@pytest.mark.parametrize(
    ("index", "field", "value", "message"),
    [
        (0, "weather_severity", "NaN", "finite and within forecast bounds"),
        (0, "observed_growth_per_decade", "0.5", "finite and within forecast bounds"),
        (0, "target_date", "1911-01-01", "exactly decade"),
        (0, "source_id", "", "every required column"),
        (10, "as_of_date", "1999-01-01", "exactly decade"),
        (10, "scenario_id", "train-01", "scenario_id cannot occur"),
        (0, "data_kind", "observed", "Do not mix"),
    ],
)
def test_invalid_training_rows_fail_explicitly(tmp_path, sample_rows, index, field, value, message):
    sample_rows[index][field] = value
    source = tmp_path / "bad.csv"
    write_rows(source, sample_rows)
    with pytest.raises(ValueError, match=message):
        CsvForecastTrainer(source, "sample-v1", allow_synthetic=True).train(tmp_path / "out.json")
    assert not (tmp_path / "out.json").exists()


def test_training_rejects_future_leakage(tmp_path, sample_rows):
    for row in sample_rows[10:12]:
        row["as_of_date"], row["target_date"] = "1999-01-01", "2009-01-01"
    source = tmp_path / "leak.csv"
    write_rows(source, sample_rows)
    with pytest.raises(ValueError, match="train targets must be available"):
        CsvForecastTrainer(source, "sample-v1", allow_synthetic=True).train(tmp_path / "out.json")


def test_training_rejects_missing_columns_and_duplicate_rows(tmp_path, sample_rows):
    source = tmp_path / "bad.csv"
    source.write_text("scenario_id,split\nsample,train\n")
    with pytest.raises(ValueError, match="missing required columns"):
        CsvForecastTrainer(source, "sample-v1", allow_synthetic=True).load_rows()
    write_rows(source, sample_rows + [sample_rows[0]])
    with pytest.raises(ValueError, match="duplicate scenario/date"):
        CsvForecastTrainer(source, "sample-v1", allow_synthetic=True).load_rows()


def test_training_rejects_insufficient_and_rank_deficient_data(tmp_path, sample_rows):
    source = tmp_path / "bad.csv"
    write_rows(source, sample_rows[3:])
    with pytest.raises(ValueError, match="at least 8 train"):
        CsvForecastTrainer(source, "sample-v1", allow_synthetic=True).train(tmp_path / "out.json")
    for row in sample_rows[:10]:
        row.update(weather_severity="20", recession_severity="30", growth_per_decade="0.05")
    write_rows(source, sample_rows)
    with pytest.raises(ValueError, match="full rank"):
        CsvForecastTrainer(source, "sample-v1", allow_synthetic=True).train(tmp_path / "out.json")


def test_csv_rejects_duplicate_headers_and_extra_values(tmp_path):
    source = tmp_path / "bad.csv"
    source.write_text("scenario_id,scenario_id\none,two\n", encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate columns"):
        CsvForecastTrainer(source, "sample-v1", allow_synthetic=True).load_rows()
    content = SAMPLE.read_text(encoding="utf-8").splitlines()
    content[1] += ",unexpected"
    source.write_text("\n".join(content) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="more values than header columns"):
        CsvForecastTrainer(source, "sample-v1", allow_synthetic=True).load_rows()


def test_cli_trains_sample_and_refuses_existing_output(tmp_path):
    output = tmp_path / "model.json"
    command = [
        sys.executable, "-m", "backend.game_agents.train_from_csv", "--input", str(SAMPLE),
        "--output", str(output), "--model-id", "sample-v1", "--allow-synthetic",
    ]
    first = subprocess.run(command, capture_output=True, text=True, check=False)
    assert first.returncode == 0, first.stderr
    before = output.read_bytes()
    second = subprocess.run(command, capture_output=True, text=True, check=False)
    assert second.returncode != 0
    assert "Training failed" in second.stderr
    assert output.read_bytes() == before
