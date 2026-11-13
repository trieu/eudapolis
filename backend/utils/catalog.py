"""Generate playable, localized exercises from the curated development catalog."""

import json
import math
from collections import Counter
from pathlib import Path
from typing import Any, Iterator, Mapping


CATALOG = Path(__file__).resolve().parents[2] / "data" / "seed" / "catalog.json"
DIFFICULTIES = ("easy", "medium", "hard")
SCENARIOS_PER_CATEGORY = 30
QUESTIONS_PER_LESSON = 2
METRICS = ("wellbeing", "wealth", "happiness")
MIN_BUILDINGS_PER_CATEGORY = 3
INFRASTRUCTURE_SYSTEMS = {
    "water": ("CRITICAL", ("water",)),
    "food": ("CRITICAL", ("food",)),
    "energy": ("CRITICAL", ("energy",)),
    "sanitation": ("CRITICAL", ("wastewater", "waste")),
    "housing": ("HIGH", ()),
    "healthcare": ("HIGH", ("healthcare",)),
    "emergency_response": ("HIGH", ("emergency_response",)),
    "transportation": ("MEDIUM", ("transportation",)),
    "education": ("MEDIUM", ("education",)),
    "public_safety": ("MEDIUM", ("public_safety",)),
    "green_space": ("LOW", ("green_space",)),
}
INFRASTRUCTURE_SERVICE_ROLES = frozenset(
    role for _, roles in INFRASTRUCTURE_SYSTEMS.values() for role in roles
) | {"river_crossing"}


def load_catalog() -> dict[str, Any]:
    """Load the curated catalog from disk."""
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    validate_catalog(catalog)
    return catalog


def building_impact_scale() -> float:
    """Return the game-balance multiplier for each placed generic building."""
    catalog = load_catalog()
    value = catalog["impactModel"]["buildingImpacts"]["buildingImpactScale"]
    return float(value)


def infrastructure_penalties() -> dict[str, dict[str, float]]:
    """Return the catalog's illustrative infrastructure penalty weights."""
    catalog = load_catalog()
    return catalog["infrastructureModel"]["penalties"]


def validate_catalog(catalog: Mapping[str, Any]) -> None:
    """Validate catalog sections, relationships, and minimum coverage.

    Args:
        catalog: Parsed catalog mapping to validate.

    Returns:
        None.

    Raises:
        ValueError: If a catalog section or relationship is invalid.
    """
    categories = _catalog_array(catalog, "categories")
    buildings = _catalog_array(catalog, "buildings")
    _validate_impact_model(catalog)
    category_ids = _validate_categories(categories)
    _validate_buildings(buildings, category_ids)
    _validate_category_coverage(category_ids, buildings)
    model = catalog.get("infrastructureModel")
    if not isinstance(model, Mapping) or not isinstance(model.get("penalties"), Mapping):
        raise ValueError("Catalog infrastructure penalties are required")
    for service, weights in model["penalties"].items():
        if service not in INFRASTRUCTURE_SYSTEMS or not isinstance(weights, Mapping) or any(
            metric not in METRICS
            or isinstance(weight, bool)
            or not isinstance(weight, (int, float))
            or not math.isfinite(weight)
            or weight < 0
            for metric, weight in weights.items()
        ):
            raise ValueError(f"Invalid infrastructure penalty: {service}")


def _catalog_array(catalog: Mapping[str, Any], section: str) -> list[Any]:
    """Return a required non-empty catalog array."""
    values = catalog.get(section)
    if not isinstance(values, list) or not values:
        raise ValueError(
            f"Catalog must contain a non-empty {section} array"
        )
    return values


def _validate_impact_model(catalog: Mapping[str, Any]) -> None:
    """Validate shared simulation dimensions and building impact scale."""
    impact_model = catalog.get("impactModel")
    if (
        not isinstance(impact_model, Mapping)
        or impact_model.get("dimensions") != list(METRICS)
    ):
        raise ValueError(
            "Catalog impact dimensions must match simulation metrics"
        )
    building_impact_model = impact_model.get("buildingImpacts")
    if not isinstance(building_impact_model, Mapping):
        raise ValueError("Catalog building impact model is required")
    impact_scale = building_impact_model.get("buildingImpactScale")
    if (
        not isinstance(impact_scale, (int, float))
        or isinstance(impact_scale, bool)
        or not math.isfinite(impact_scale)
        or not 0 <= impact_scale <= 5
    ):
        raise ValueError(
            "Catalog building impact scale must be between 0 and 5"
        )


def _validate_categories(categories: list[Any]) -> list[str]:
    """Validate category fields and return category IDs in declared order."""
    category_ids = []
    for index, category in enumerate(categories):
        category_id = _validate_category(category, index)
        category_ids.append(category_id)
    if len(category_ids) != len(set(category_ids)):
        raise ValueError("Duplicate category IDs in catalog")
    return category_ids


def _validate_category(category: Any, index: int) -> str:
    """Validate one category and return its identifier."""
    if not isinstance(category, Mapping):
        raise ValueError("Invalid category entry")
    category_id = category.get("id")
    if not isinstance(category_id, str) or not category_id:
        raise ValueError("Category ID is required")
    if any(
        not isinstance(category.get(language), str)
        or not category[language].strip()
        for language in ("en", "vi")
    ):
        raise ValueError(f"Missing category translation: {category_id}")
    if (
        not isinstance(category.get("index"), int)
        or isinstance(category["index"], bool)
        or category["index"] != index
    ):
        raise ValueError(f"Invalid category index: {category_id}")
    energy_cost = category.get("energyCost")
    if (
        not isinstance(energy_cost, int)
        or isinstance(energy_cost, bool)
        or energy_cost < 0
    ):
        raise ValueError(f"Invalid category energy cost: {category_id}")
    impacts = category.get("impacts")
    if (
        not isinstance(impacts, list)
        or len(impacts) != len(METRICS)
        or any(
            not isinstance(value, int)
            or isinstance(value, bool)
            or not 0 <= value <= 3
            for value in impacts
        )
    ):
        raise ValueError(f"Invalid category impacts: {category_id}")
    tradeoffs = category.get("tradeoffs")
    if not isinstance(tradeoffs, Mapping) or any(
        not isinstance(tradeoffs.get(language), str)
        or not tradeoffs[language].strip()
        for language in ("en", "vi")
    ):
        raise ValueError(f"Missing category tradeoffs: {category_id}")
    return category_id


def _validate_buildings(
    buildings: list[Any],
    category_ids: list[str],
) -> None:
    """Validate building fields, category unlocks, and unique IDs."""
    building_ids = []
    category_indices = {
        category_id: index for index, category_id in enumerate(category_ids)
    }
    for building in buildings:
        building_id = _validate_building(building, category_indices)
        building_ids.append(building_id)
    if len(building_ids) != len(set(building_ids)):
        raise ValueError("Duplicate building IDs in catalog")


def _validate_building(
    building: Any,
    category_indices: Mapping[str, int],
) -> str:
    """Validate one building and return its identifier."""
    if not isinstance(building, Mapping):
        raise ValueError("Invalid building entry")
    building_id = building.get("id")
    category_id = building.get("category")
    if not isinstance(building_id, str) or not building_id:
        raise ValueError("Building ID is required")
    if not isinstance(category_id, str) or category_id not in category_indices:
        raise ValueError(f"Invalid building category: {building_id}")
    if any(
        not isinstance(building.get(field), str)
        or not building[field].strip()
        for field in ("en", "vi", "icon")
    ):
        raise ValueError(f"Missing building name or icon: {building_id}")
    cost = building.get("cost")
    if not isinstance(cost, int) or isinstance(cost, bool) or cost < 0:
        raise ValueError(f"Invalid building cost: {building_id}")
    _validate_building_values(building, building_id)
    _validate_building_unlock(building, building_id, category_indices)
    return building_id


def _validate_building_values(
    building: Mapping[str, Any],
    building_id: str,
) -> None:
    """Validate capacity, resident units, and impact scores."""
    for field in ("capacity", "residents"):
        value = building.get(field)
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
            or value < 0
        ):
            raise ValueError(f"Invalid building {field}: {building_id}")
    services = building.get("infrastructureServices", [])
    if not isinstance(services, list) or any(
        not isinstance(service, str) or service not in INFRASTRUCTURE_SERVICE_ROLES
        for service in services
    ) or len(services) != len(set(services)):
        raise ValueError(f"Invalid infrastructure services: {building_id}")
    impacts = building.get("impacts")
    if (
        not isinstance(impacts, list)
        or len(impacts) != len(METRICS)
        or any(
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
            for value in impacts
        )
    ):
        raise ValueError(f"Invalid building impacts: {building_id}")


def _validate_building_unlock(
    building: Mapping[str, Any],
    building_id: str,
    category_indices: Mapping[str, int],
) -> None:
    """Ensure the building unlock points to its category."""
    unlock = building.get("unlock")
    unlock_category_id = building.get("unlockCategoryId")
    category_id = building["category"]
    expected_unlock = category_indices[category_id]
    if not isinstance(unlock, int) or isinstance(unlock, bool):
        raise ValueError(f"Invalid unlock index: {building_id}")
    if unlock == -1:
        if unlock_category_id is not None:
            raise ValueError(f"Invalid initial unlock category: {building_id}")
    elif unlock != expected_unlock or unlock_category_id != category_id:
        raise ValueError(f"Building unlock does not match category: {building_id}")


def _validate_category_coverage(
    category_ids: list[str],
    buildings: list[Any],
) -> None:
    """Require the minimum number of buildings in every category."""
    counts = Counter(building["category"] for building in buildings)
    underfilled = sorted(
        category_id
        for category_id in category_ids
        if counts[category_id] < MIN_BUILDINGS_PER_CATEGORY
    )
    if underfilled:
        raise ValueError(
            "Categories must have at least "
            f"{MIN_BUILDINGS_PER_CATEGORY} buildings: {', '.join(underfilled)}"
        )


def impact_scores(values: list[int | float]) -> dict[str, int | float]:
    """Map catalog impact values to named simulation metrics."""
    return dict(zip(METRICS, values))


def _build_question_content(
    category: str,
    language: str,
    difficulty: str,
    number: int,
    question_index: int,
) -> tuple[int, str, str]:
    """Calculate one answer and its localized prompt and explanation."""
    units = 2 + (number + question_index) % 8
    capacity = 5 + number + question_index

    if difficulty == "easy":
        answer = units * capacity
        if language == "en":
            prompt = (f"{category}: {units} service points can each serve {capacity} people. "
                      "How many people can they serve in total?")
            explanation = f"Multiply service points by capacity: {units} × {capacity} = {answer}."
        else:
            prompt = (f"{category}: {units} điểm dịch vụ, mỗi điểm phục vụ được {capacity} người. "
                      "Tổng cộng có thể phục vụ bao nhiêu người?")
            explanation = f"Nhân số điểm dịch vụ với sức chứa: {units} × {capacity} = {answer}."
    elif difficulty == "medium":
        existing = units * capacity
        gap = 1 + (number * 3 + question_index) % (capacity * 2)
        demand = existing + gap
        answer = gap
        if language == "en":
            prompt = (f"{category}: {units} service points each serve {capacity} people, "
                      f"but {demand} people need service. How many people lack capacity?")
            explanation = f"Capacity is {units} × {capacity} = {existing}; the gap is {demand} − {existing} = {answer}."
        else:
            prompt = (f"{category}: {units} điểm dịch vụ, mỗi điểm phục vụ {capacity} người, "
                      f"nhưng có {demand} người cần dịch vụ. Còn thiếu năng lực phục vụ bao nhiêu người?")
            explanation = f"Năng lực là {units} × {capacity} = {existing}; phần thiếu là {demand} − {existing} = {answer}."
    else:
        upgrade = 1 + number % 4
        upgraded = units * (capacity + upgrade)
        demand = upgraded + capacity * (1 + number % 4) + 1 + question_index
        gap = demand - upgraded
        answer = (gap + capacity - 1) // capacity
        if language == "en":
            prompt = (f"{category}: {units} existing service points each serve {capacity} people. "
                      f"An upgrade adds {upgrade} places to each existing point. Demand is {demand} people; "
                      f"each new point serves {capacity}. What is the minimum number of new points needed?")
            explanation = (f"Upgraded capacity is {upgraded}; the remaining gap is {gap}. "
                           f"Divide {gap} by {capacity} and round up to {answer}.")
        else:
            prompt = (f"{category}: {units} điểm dịch vụ hiện có, mỗi điểm phục vụ {capacity} người. "
                      f"Nâng cấp thêm {upgrade} chỗ cho mỗi điểm hiện có. Nhu cầu là {demand} người; "
                      f"mỗi điểm mới phục vụ {capacity} người. Cần ít nhất bao nhiêu điểm mới?")
            explanation = (f"Năng lực sau nâng cấp là {upgraded}; còn thiếu {gap}. "
                           f"Chia {gap} cho {capacity} và làm tròn lên thành {answer}.")

    return answer, prompt, explanation


def make_question(category_id: str, category: str, language: str, difficulty: str,
                  number: int, question_index: int) -> dict[str, Any]:
    """Build one deterministic, localized multiple-choice question."""
    answer, prompt, explanation = _build_question_content(
        category, language, difficulty, number, question_index
    )
    values = [answer, answer + 1, answer + 2]
    shift = (number + question_index) % len(values)
    values = values[shift:] + values[:shift]
    return {
        "id": f"{category_id}-{difficulty}-{number + 1:03d}-{question_index + 1}",
        "prompt": prompt,
        "options": [
            {"text": str(value), "score": 3 if value == answer else 0, "feedback": explanation}
            for value in values
        ],
    }


def _lesson_facts(language: str) -> list[str]:
    """Return the localized facts shared by a lesson's questions."""
    if language == "en":
        return [
            "A service point is an illustrative planning unit, not a real-world capacity estimate.",
            "Total capacity equals the number of service points multiplied by the capacity of each point.",
            "Subtract capacity from demand to find a gap. Round up when a partial new point is not possible.",
        ]
    return [
        "Điểm dịch vụ là đơn vị lập kế hoạch minh họa, không phải ước tính năng lực thực tế.",
        "Tổng năng lực bằng số điểm dịch vụ nhân với năng lực của mỗi điểm.",
        "Lấy nhu cầu trừ năng lực để tìm phần thiếu. Làm tròn lên khi không thể xây một phần điểm mới.",
    ]


def make_lesson(category: Mapping[str, Any], language: str, difficulty: str,
                number: int, sort_order: int) -> dict[str, Any]:
    """Build one localized lesson and its deterministic questions."""
    name = category[language]
    return {
        "id": f"{category['id']}-{difficulty}-{number + 1:03d}",
        "title": f"{name}: {'scenario' if language == 'en' else 'tình huống'} {number + 1}",
        "subject": name,
        "difficulty": difficulty,
        "facts": _lesson_facts(language),
        "questions": [
            make_question(category["id"], name, language, difficulty, number, question_index)
            for question_index in range(QUESTIONS_PER_LESSON)
        ],
        "sort_order": sort_order,
        "impact_scores": impact_scores(category["impacts"]),
    }


def lesson_sort_order(category_index: int, category_count: int, difficulty_index: int,
                      number: int, scenarios_per_category: int, religion_index: int | None) -> int:
    """Keep legacy lesson orders stable while appending religion lessons."""
    if religion_index is None:
        return (difficulty_index * scenarios_per_category + number) * category_count + category_index
    legacy_count = category_count - 1
    if category_index == religion_index:
        return (legacy_count * len(DIFFICULTIES) * scenarios_per_category
                + difficulty_index * scenarios_per_category + number)
    legacy_index = category_index if category_index < religion_index else category_index - 1
    return (difficulty_index * scenarios_per_category + number) * legacy_count + legacy_index


def generate_lessons(catalog: Mapping[str, Any], language: str) -> Iterator[dict[str, Any]]:
    """Yield every difficulty/category lesson in stable catalog order."""
    categories = catalog["categories"]
    religion_index = next((i for i, category in enumerate(categories) if category["id"] == "religion"), None)
    indexed = list(enumerate(categories))
    groups = ([item for item in indexed if item[0] != religion_index],
              [item for item in indexed if item[0] == religion_index])
    for group in groups:
        for difficulty_index, difficulty in enumerate(DIFFICULTIES):
            for number in range(SCENARIOS_PER_CATEGORY):
                for category_index, category in group:
                    sort_order = lesson_sort_order(category_index, len(categories), difficulty_index,
                                                   number, SCENARIOS_PER_CATEGORY, religion_index)
                    yield make_lesson(category, language, difficulty, number, sort_order)
