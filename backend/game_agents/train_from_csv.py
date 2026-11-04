"""Train an offline forecaster from explicitly split CSV observations."""

import argparse
import csv
import hashlib
import io
import json
import math
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
from sklearn.linear_model import LinearRegression

from backend.game_agents.forecast import BOUNDS, FEATURES, TARGETS, forecast_features


REQUIRED_COLUMNS = (
    "scenario_id", "region_id", "source_id", "data_kind", "split", "as_of_date", "target_date",
    "decade", "weather_severity", "recession_severity", "growth_per_decade",
    "observed_weather_severity", "observed_recession_severity", "observed_growth_per_decade",
)
SPLITS = ("train", "calibration", "test")


@dataclass(frozen=True)
class ForecastRow:
    """A point-in-time input and its observed future targets."""

    scenario_id: str
    region_id: str
    split: str
    as_of_date: date
    target_date: date
    features: list[float]
    targets: list[float]
    data_kind: str
    source_id: str


class CsvForecastTrainer:
    """Validate a CSV and train an offline, versioned forecast artifact."""

    def __init__(self, input_path: Path, model_id: str, *, allow_synthetic: bool = False):
        """Configure the source, artifact identity, and sample-data policy."""
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}", model_id):
            raise ValueError("model_id must be 1-100 letters, digits, dots, underscores or hyphens")
        self.input_path = input_path
        self.model_id = model_id
        self.allow_synthetic = allow_synthetic
        self.dataset_sha256 = ""

    def _parse_row(self, row: dict[str, str], line: int) -> ForecastRow:
        """Validate a row's identity, chronology, horizon, and numeric bounds."""
        if None in row:
            raise ValueError(f"CSV line {line}: more values than header columns")
        if any(not (row.get(column) or "").strip() for column in REQUIRED_COLUMNS):
            raise ValueError(f"CSV line {line}: every required column must be populated")
        split = row["split"].strip()
        kind = row["data_kind"].strip()
        if split not in SPLITS:
            raise ValueError(f"CSV line {line}: split must be train, calibration, or test")
        if kind not in ("observed", "synthetic"):
            raise ValueError(f"CSV line {line}: data_kind must be observed or synthetic")
        if kind == "synthetic" and not self.allow_synthetic:
            raise ValueError(f"CSV line {line}: synthetic data requires --allow-synthetic")
        try:
            as_of = date.fromisoformat(row["as_of_date"])
            target_date = date.fromisoformat(row["target_date"])
            decade = int(row["decade"])
            inputs = [float(row[column]) for column in (
                "weather_severity", "recession_severity", "growth_per_decade"
            )]
            targets = [float(row[column]) for column in (
                "observed_weather_severity", "observed_recession_severity", "observed_growth_per_decade"
            )]
        except ValueError as error:
            raise ValueError(f"CSV line {line}: invalid date, decade, or numeric value") from error
        if not 1 <= decade <= 10 or (
            target_date.year != as_of.year + 10 * decade
            or (target_date.month, target_date.day) != (as_of.month, as_of.day)
        ):
            raise ValueError(f"CSV line {line}: target_date must be exactly decade × 10 years after as_of_date")
        for values in (inputs, targets):
            if any(not math.isfinite(value) or not lower <= value <= upper
                   for value, (lower, upper) in zip(values, BOUNDS)):
                raise ValueError(f"CSV line {line}: values must be finite and within forecast bounds")
        return ForecastRow(
            scenario_id=row["scenario_id"].strip(), region_id=row["region_id"].strip(),
            split=split, as_of_date=as_of, target_date=target_date,
            features=forecast_features(inputs[0], inputs[1], inputs[2], decade),
            targets=targets, data_kind=kind, source_id=row["source_id"].strip(),
        )

    def load_rows(self) -> list[ForecastRow]:
        """Load CSV records and reject missing columns and duplicate observations."""
        data = self.input_path.read_bytes()
        self.dataset_sha256 = hashlib.sha256(data).hexdigest()
        with io.StringIO(data.decode("utf-8-sig"), newline="") as file:
            reader = csv.DictReader(file)
            columns = reader.fieldnames or []
            if len(set(columns)) != len(columns):
                raise ValueError("CSV header contains duplicate columns")
            missing = set(REQUIRED_COLUMNS) - set(columns)
            if missing:
                raise ValueError(f"CSV is missing required columns: {', '.join(sorted(missing))}")
            rows = [self._parse_row(row, line) for line, row in enumerate(reader, start=2)]
        if not rows:
            raise ValueError("CSV has no data rows")
        identities = [(row.scenario_id, row.as_of_date, row.target_date) for row in rows]
        if len(set(identities)) != len(identities):
            raise ValueError("CSV contains duplicate scenario/date observations")
        if len({row.data_kind for row in rows}) != 1:
            raise ValueError("Do not mix observed and synthetic rows in one model")
        return rows

    @staticmethod
    def _split_rows(rows: list[ForecastRow]) -> dict[str, list[ForecastRow]]:
        """Validate independent scenarios and point-in-time separation across splits."""
        splits = {name: [row for row in rows if row.split == name] for name in SPLITS}
        if len(splits["train"]) < 8 or len(splits["calibration"]) < 2 or len(splits["test"]) < 2:
            raise ValueError("Require at least 8 train, 2 calibration, and 2 test rows")
        groups = [{row.scenario_id for row in splits[name]} for name in SPLITS]
        if any(groups[left] & groups[right] for left in range(3) for right in range(left + 1, 3)):
            raise ValueError("A scenario_id cannot occur in more than one split")
        for earlier, later in zip(SPLITS, SPLITS[1:]):
            if max(row.target_date for row in splits[earlier]) > min(row.as_of_date for row in splits[later]):
                raise ValueError(f"{earlier} targets must be available by every {later} as_of_date")
        return splits

    def train(self, output_path: Path) -> dict:
        """Train, evaluate, and exclusively create an offline JSON model artifact."""
        if output_path.suffix != ".json":
            raise ValueError("Output must be a .json file")
        rows = self.load_rows()
        splits = self._split_rows(rows)
        train_x = np.asarray([row.features for row in splits["train"]])
        train_y = np.asarray([row.targets for row in splits["train"]])
        if np.linalg.matrix_rank(np.column_stack((np.ones(len(train_x)), train_x))) < len(FEATURES) + 1:
            raise ValueError("Training features must have full rank; provide more varied observations")
        model = LinearRegression().fit(train_x, train_y)
        calibration_x = np.asarray([row.features for row in splits["calibration"]])
        calibration_y = np.asarray([row.targets for row in splits["calibration"]])
        residuals = calibration_y - model.predict(calibration_x)
        test_x = np.asarray([row.features for row in splits["test"]])
        test_y = np.asarray([row.targets for row in splits["test"]])
        test_predictions = np.clip(model.predict(test_x), [bound[0] for bound in BOUNDS],
                                   [bound[1] for bound in BOUNDS])
        test_mae = np.abs(test_y - test_predictions).mean(axis=0)
        artifact = {
            "model_id": self.model_id,
            "feature_contract": "eudapolis-forecast-v2",
            "features": FEATURES,
            "targets": TARGETS,
            "intercept": np.asarray(model.intercept_).tolist(),
            "coefficients": np.asarray(model.coef_).tolist(),
            "residual_p10": np.minimum(0, np.quantile(residuals, 0.1, axis=0)).tolist(),
            "residual_p90": np.maximum(0, np.quantile(residuals, 0.9, axis=0)).tolist(),
            "training": {
                "kind": rows[0].data_kind,
                "dataset_sha256": self.dataset_sha256,
                "region_ids": sorted({row.region_id for row in rows}),
                "source_ids": sorted({row.source_id for row in rows}),
                "split_rows": {name: len(splits[name]) for name in SPLITS},
                "test_mae": dict(zip(TARGETS, np.asarray(test_mae).tolist())),
                "warning": "Offline model; index definitions, representativeness and accuracy require independent review.",
            },
        }
        serialized = json.dumps(artifact, indent=2, sort_keys=True, allow_nan=False) + "\n"
        with output_path.open("x", encoding="utf-8") as file:
            file.write(serialized)
        return artifact


def main() -> None:
    """Parse command-line options and report training results."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="CSV with explicitly assigned splits")
    parser.add_argument("--output", type=Path, required=True, help="New JSON artifact path; never overwritten")
    parser.add_argument("--model-id", required=True, help="Unique, versioned model identifier")
    parser.add_argument("--allow-synthetic", action="store_true", help="Allow illustrative synthetic CSV rows")
    args = parser.parse_args()
    try:
        artifact = CsvForecastTrainer(args.input, args.model_id, allow_synthetic=args.allow_synthetic).train(args.output)
    except (ValueError, OSError) as error:
        parser.exit(2, f"Training failed: {error}\n")
    print(f"Created {args.output}; test MAE: {artifact['training']['test_mae']}")


if __name__ == "__main__":
    main()
