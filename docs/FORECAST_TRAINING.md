# Forecast training and CSV contract

## Status and limitations

The game's `DefaultForecaster` is a multi-output linear model used by the
synthetic hybrid simulation. Existing v1 and v2 artifacts are **not real-world
forecasts**. The offline `CsvForecastTrainer` can fit a candidate model using
your own observations, but it does not fetch data, define indices, approve a
model, alter the database, or make planning predictions trustworthy.

The [sample CSV](forecast_training_sample.csv) contains **invented synthetic
rows**, not real observations. Its dates and values demonstrate file shape
and chronological splits only; its tiny calibration/test sets cannot support
a credible accuracy claim. Do not relabel or use those rows as actual data.
Obtain appropriately licensed, representative aggregate observations and have
domain experts define and validate the index mappings before real training.

## CSV fields

One row represents a scenario's input snapshot at `as_of_date` and the
corresponding observed outcomes at `target_date`. All fields are required.
Use UTF-8 CSV with a header, ISO `YYYY-MM-DD` dates, and decimal numbers.

| Column | Meaning |
|---|---|
| `scenario_id` | Nonempty identifier, globally unique to one split. A scenario may have multiple distinct horizons. |
| `region_id` | Nonempty identifier for the aggregate geography; no person-level information. |
| `source_id` | Nonempty dataset/source identifier, without credentials or personal information. |
| `data_kind` | `observed` for real observations; `synthetic` for examples. A file cannot mix kinds. |
| `split` | `train`, `calibration`, or `test`; assign deliberately before training. |
| `as_of_date` | Date when **all input values were available**. |
| `target_date` | Observation date, exactly `decade × 10` calendar years after `as_of_date`, with the same month and day. |
| `decade` | Integer forecast horizon from 1 through 10, in ten-year steps. |
| `weather_severity` | Generic weather-profile severity game index, 0–100, as of the input date. It does not encode weather type. |
| `recession_severity` | Baseline recession severity game index, 0–100, as of the input date. |
| `growth_per_decade` | Baseline fractional population growth per decade, -0.1–0.2; `0.06` means 6%, not 0.06%. |
| `observed_weather_severity` | Future generic weather-profile severity, 0–100, at the target date. The selected weather type remains fixed by the simulation input. |
| `observed_recession_severity` | Future recession game index, 0–100, measured at the target date. |
| `observed_growth_per_decade` | Future fractional growth per decade, -0.1–0.2, measured at the target date. |

Weather and recession severity are **game indices**, not standard physical or
economic units. The generic weather index does not represent a physical
measurement or identify a hazard type. Before using real datasets, document an
expert-reviewed, consistent conversion for inputs and labels, including
source, geography, period, aggregation, version and units. Do not substitute
rainfall, wind speed, unemployment, or another measurement without a justified
mapping.
Never use data published after the input cutoff; revise rows if sources were
published or corrected later than `as_of_date`.

The trainer computes `weather_x_decade` and `recession_x_decade` internally;
do not supply those derived columns. It accepts finite values only and rejects
duplicate scenario/date records. Scenarios cannot cross splits. Every training
target date must be no later than every calibration input date; every
calibration target must likewise be available by every test input date. This
prevents the obvious temporal leakage enforced by the tool, but users must also
check source publication dates, revisions, geographic overlap, and other forms
of leakage. The file needs at least 8 training, 2 calibration and 2 test rows;
the training feature matrix including intercept must have full rank. These are
mechanical minimums, not scientifically adequate sample sizes.

## Run offline

Install the project's existing dependencies and, from the repository root,
try the illustrative sample:

```sh
.venv/bin/python -m backend.game_agents.train_from_csv \
  --input docs/forecast_training_sample.csv \
  --output /tmp/eudapolis-example-model.json \
  --model-id illustrative-v1 \
  --allow-synthetic
```

The output must be a **new** `.json` file; the trainer refuses to overwrite an
existing artifact. Delete or rename the example output before rerunning.
`--allow-synthetic` is required for synthetic rows and does not permit mixing
them with observed rows. For actual observations, prepare a separate CSV with
`data_kind=observed`, assign independent chronological splits, omit that flag,
and choose a unique versioned `--model-id` and output path.

The trainer fits training rows only. It derives residual P10/P90 offsets from
calibration rows, extends the offsets to include the point estimate when
needed, and reports clipped point-prediction MAE on test rows. The JSON stores
the feature contract, coefficients, residual offsets, data kind, source and
region identifiers, dataset SHA-256, split counts and test MAE. Compare models
on the *same untouched test data* and assess calibration, uncertainty,
coverage, subgroup performance, drift, and domain validity before approval.
One tiny sample or an in-sample score is not a release criterion.

The artifact matches the numerical contract checked by
[`DefaultForecaster`](../backend/game_agents/forecast.py), but remains an
offline candidate. The current simulation API labels forecast output
`data_kind=synthetic` unconditionally, and there is no real-data deployment or
provenance workflow. **Do not attach an observed-data artifact to a live rule**
until that labeling, independent validation, access controls and release
process have been implemented. Never overwrite the existing pinned v1/v2
artifacts: their hashes are stored in rules and saved runs depend on them.

At runtime, `DefaultForecaster` validates and loads the pinned artifact once
per simulation, then reuses its immutable numeric parameters for each
prediction. Model-load and simulation lifecycle events are written to
`backend.log` under the configured `LOG_DIRECTORY` (default `./logs`) through the
shared [`backend/utils/logging_utils.py`](../backend/utils/logging_utils.py)
utility; the rotating log is ignored by Git and does not include forecast
input values.

For the current synthetic model, see
[`TECHNICAL_DESIGN_SIMULATION.md`](TECHNICAL_DESIGN_SIMULATION.md) and
[`database_schema.md`](database_schema.md).
