# Backend Python Clean-Code Audit

| Audit date | 2026-11-08 |
| --- | --- |
| Status | Findings only; no backend code changes made |
| Standard | [Python Clean Code Principles](../skills_python_clean_code.md) |

## Executive summary

The audit covered all 60 Python files under `backend/` (12,343 lines).
The backend does not fully meet the documented clean-code standard. The
largest opportunities are reducing oversized functions, clarifying type
contracts, and applying the 79-character line limit where it improves
readability. These changes should be made incrementally and validated against
the current behavior; a mechanical rewrite of all files is not recommended.

| Check | Audit result |
| --- | ---: |
| Python files inspected | 60 |
| Source lines inspected | 12,343 |
| Lines longer than 79 characters | 1,173 |
| Functions longer than 50 lines | 46 |
| Functions with more than 5 parameters | 25 |
| Functions missing a return annotation | 105 |
| Public functions missing docstrings | 41 |
| Pylance type diagnostics | 34 |
| Pylance unused-symbol diagnostics | 24 |

AST-based counts are mechanical indicators, not a substitute for review:
some functions may be intentionally private, framework-bound, generated, or
constrained by existing interfaces. The line-length count also includes
expressions and strings that may not benefit from wrapping.

## Scope and method

- Enumerated Python source files under `backend/`.
- Read the coding rules in the standard linked above.
- Checked code structure, naming, annotations, docstrings, exception handling,
  function size, parameter count, line length, and Pylance diagnostics.
- Ran `PYTHONPATH=. .venv/bin/python -m pytest -q` as a current test signal.

The audit found no actual camelCase Python function names and no high-confidence
mutable module-global state. CamelCase in model/schema fields is an intentional
data/API compatibility convention and should not be renamed as a style-only
change.

## Prioritized refactoring candidates

These are maintainability candidates, not confirmed behavioral defects. Keep
each refactor small, preserve domain rules, and add or run focused tests before
moving to the next area.

### 1. Simulation and historical simulation orchestration

- [`timeline()`](../../backend/game_agents/simulation.py#L1033) spans about 254
  lines. Consider extracting timeline construction, event processing, and
  result formatting into focused helpers.
- [`step()`](../../backend/services/historical_simulation.py#L525) spans about
  226 lines; another `step()` begins around line 996 and spans about 346 lines.
  Separate demographic, economic, weather, and state-transition operations
  while preserving calculation order.
- `evaluate()` and `advance_year()` in
  [`historical_simulation.py`](../../backend/services/historical_simulation.py)
  are also longer than 60 lines; isolate calculation from state mutation and
  response construction.

### 2. Seeder orchestration and mapping

- [`LessonMapper.to_entity()`](../../backend/scripts/seed_lessons.py#L1155)
  spans about 134 lines and has 8 parameters.
- [`generate_batch()`](../../backend/scripts/seed_lessons.py#L892) spans about
  137 lines.
- [`LessonSeeder.run()`](../../backend/scripts/seed_lessons.py#L1434) spans
  about 124 lines and has 11 parameters.

Potential improvements include separating validation/conversion from
serialization and persistence, and grouping related batch inputs in a typed
object. Preserve transaction boundaries, batching, and concurrent error
propagation.

### 3. API handlers and service boundaries

- [`save_game_state()`](../../backend/api_routers/game_state_api.py#L41) spans
  about 108 lines. Consider separating request validation, persistence, and
  response construction.
- [`content()`](../../backend/api_routers/content_api.py#L156) spans about 115
  lines. Separate query/filtering from response mapping without moving business
  logic into the router.
- [`insights()`](../../backend/api_routers/system_api.py#L453) spans about 139
  lines. Extract aggregation and serialization into service-level helpers.
- [`create_city_map()`](../../backend/services/city_maps.py#L222) has 9
  parameters. Review whether a typed request object would make the call
  contract clearer.
- [`snapshot_inputs()`](../../backend/services/simulation_inputs.py#L152)
  spans about 83 lines; separate snapshot collection, normalization, and
  serialization if tests support the boundary.

### 4. Validation and simulation calculations

- [`validate_catalog()`](../../backend/utils/catalog.py#L32) spans about 105
  lines. Consider focused validators for catalog sections.
- [`resolve_weather_profile()`](../../backend/services/weather_simulation.py#L57)
  and [`calculate_weather_effect()`](../../backend/services/weather_simulation.py#L121)
  span about 62 and 94 lines respectively.
- [`calculate_housing_metrics()`](../../backend/services/housing.py#L52)
  spans about 79 lines. Any extraction must retain the existing formulas and
  domain constants.

### 5. Type contracts, docstrings, and formatting

- Pylance reports 18 optional-member-access, 13 argument-type, 2 attribute
  access, and 1 optional-subscript diagnostic. Many relate to optional
  database query results in
  [`simulation.py`](../../backend/game_agents/simulation.py#L712); verify the
  runtime invariant and handle missing records explicitly rather than adding
  casts.
- Pylance reports an unknown `rowcount` attribute on a SQLAlchemy result in
  [`profile_dao.py`](../../backend/admin/profile_dao.py#L88). Check the result
  type and supported API before changing the implementation.
- Add return annotations and public API docstrings in focused changes. Avoid
  broad annotation changes that obscure the behavior being reviewed.
- Address long lines as nearby code is touched. The largest line-count
  concentrations are
  [`historical_simulation.py`](../../backend/services/historical_simulation.py),
  [`simulation.py`](../../backend/game_agents/simulation.py),
  [`auth_api.py`](../../backend/api_routers/auth_api.py),
  [`seed_city_maps.py`](../../backend/scripts/seed_city_maps.py),
  and [`system_api.py`](../../backend/api_routers/system_api.py).

## Exception-handling findings

The only broad `except Exception` handlers found are in
[`seed_lessons.py`](../../backend/scripts/seed_lessons.py#L1403) and around
line 1541:

- The repository handler rolls back the transaction and re-raises the error.
- The batch handler logs a failed future, allows already-submitted work to
  finish, then re-raises the first failure.

These catches are not silent fallbacks. Do not narrow or remove them without
preserving rollback, logging, and concurrent-task failure behavior. No bare
`except:` handler was found.

## Current test status

The full test command
`PYTHONPATH=. .venv/bin/python -m pytest -q` reported 15 failures:

- **Catalog and simulation (9):** expanded catalog gameplay, catalog balance,
  faith-building comparison, core reference city, market capacity, HCM
  reference layout, saved-city snapshot, rule dataset/timeline effects, and
  zero-population weather.
- **Lesson seeding (2):** database URL environment handling with environment
  and dotenv settings.
- **Simulation input seeding (1):** scenario inputs driving existing rules.
- **UI icon checks (3):** city canvas icon overlay, admin button icons, and
  JSON-editor controls.

These failures were observed during this audit; no baseline comparison was
performed. They must be investigated before using the full suite as a green
refactor validation signal.

## Suggested execution order

1. Investigate the 15 failing tests and establish a reliable baseline.
2. Resolve Pylance type errors with focused tests, starting with optional
   database results and the SQLAlchemy result access.
3. Refactor one high-complexity simulation or seeder function at a time,
   retaining existing behavior and running its targeted tests.
4. Improve API/service boundaries and add missing public annotations and
   docstrings as those areas are changed.
5. Apply line wrapping incrementally; avoid a repository-wide formatting diff.

For each implementation step, record the affected symbols, tests run, and any
remaining diagnostic or compatibility constraint.