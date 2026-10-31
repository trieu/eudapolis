"""Generate playable, localized exercises from the curated development catalog."""

import json
from pathlib import Path
from typing import Any, Iterator, Mapping


CATALOG = Path(__file__).resolve().parents[2] / "data" / "seed" / "catalog.json"
DIFFICULTIES = ("easy", "medium", "hard")
SCENARIOS_PER_TOPIC = 30
QUESTIONS_PER_LESSON = 2
METRICS = ("wellbeing", "wealth", "happiness")


def load_catalog() -> dict[str, Any]:
    """Load the curated catalog from disk."""
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def impact_scores(values: list[int | float]) -> dict[str, int | float]:
    """Map catalog impact values to named simulation metrics."""
    return dict(zip(METRICS, values))


def _build_question_content(
    topic: str,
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
            prompt = (f"{topic}: {units} service points can each serve {capacity} people. "
                      "How many people can they serve in total?")
            explanation = f"Multiply service points by capacity: {units} × {capacity} = {answer}."
        else:
            prompt = (f"{topic}: {units} điểm dịch vụ, mỗi điểm phục vụ được {capacity} người. "
                      "Tổng cộng có thể phục vụ bao nhiêu người?")
            explanation = f"Nhân số điểm dịch vụ với sức chứa: {units} × {capacity} = {answer}."
    elif difficulty == "medium":
        existing = units * capacity
        gap = 1 + (number * 3 + question_index) % (capacity * 2)
        demand = existing + gap
        answer = gap
        if language == "en":
            prompt = (f"{topic}: {units} service points each serve {capacity} people, "
                      f"but {demand} people need service. How many people lack capacity?")
            explanation = f"Capacity is {units} × {capacity} = {existing}; the gap is {demand} − {existing} = {answer}."
        else:
            prompt = (f"{topic}: {units} điểm dịch vụ, mỗi điểm phục vụ {capacity} người, "
                      f"nhưng có {demand} người cần dịch vụ. Còn thiếu năng lực phục vụ bao nhiêu người?")
            explanation = f"Năng lực là {units} × {capacity} = {existing}; phần thiếu là {demand} − {existing} = {answer}."
    else:
        upgrade = 1 + number % 4
        upgraded = units * (capacity + upgrade)
        demand = upgraded + capacity * (1 + number % 4) + 1 + question_index
        gap = demand - upgraded
        answer = (gap + capacity - 1) // capacity
        if language == "en":
            prompt = (f"{topic}: {units} existing service points each serve {capacity} people. "
                      f"An upgrade adds {upgrade} places to each existing point. Demand is {demand} people; "
                      f"each new point serves {capacity}. What is the minimum number of new points needed?")
            explanation = (f"Upgraded capacity is {upgraded}; the remaining gap is {gap}. "
                           f"Divide {gap} by {capacity} and round up to {answer}.")
        else:
            prompt = (f"{topic}: {units} điểm dịch vụ hiện có, mỗi điểm phục vụ {capacity} người. "
                      f"Nâng cấp thêm {upgrade} chỗ cho mỗi điểm hiện có. Nhu cầu là {demand} người; "
                      f"mỗi điểm mới phục vụ {capacity} người. Cần ít nhất bao nhiêu điểm mới?")
            explanation = (f"Năng lực sau nâng cấp là {upgraded}; còn thiếu {gap}. "
                           f"Chia {gap} cho {capacity} và làm tròn lên thành {answer}.")

    return answer, prompt, explanation


def make_question(topic_id: str, topic: str, language: str, difficulty: str,
                  number: int, question_index: int) -> dict[str, Any]:
    """Build one deterministic, localized multiple-choice question."""
    answer, prompt, explanation = _build_question_content(
        topic, language, difficulty, number, question_index
    )
    values = [answer, answer + 1, answer + 2]
    shift = (number + question_index) % len(values)
    values = values[shift:] + values[:shift]
    return {
        "id": f"{topic_id}-{difficulty}-{number + 1:03d}-{question_index + 1}",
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


def make_lesson(topic: Mapping[str, Any], language: str, difficulty: str,
                number: int, sort_order: int) -> dict[str, Any]:
    """Build one localized lesson and its deterministic questions."""
    name = topic[language]
    return {
        "id": f"{topic['id']}-{difficulty}-{number + 1:03d}",
        "title": f"{name}: {'scenario' if language == 'en' else 'tình huống'} {number + 1}",
        "subject": name,
        "difficulty": difficulty,
        "facts": _lesson_facts(language),
        "questions": [
            make_question(topic["id"], name, language, difficulty, number, question_index)
            for question_index in range(QUESTIONS_PER_LESSON)
        ],
        "sort_order": sort_order,
        "impact_scores": impact_scores(topic["impacts"]),
    }


def generate_lessons(catalog: Mapping[str, Any], language: str) -> Iterator[dict[str, Any]]:
    """Yield every difficulty/topic lesson in stable catalog order."""
    sort_order = 0
    for difficulty in DIFFICULTIES:
        for number in range(SCENARIOS_PER_TOPIC):
            for topic in catalog["topics"]:
                yield make_lesson(topic, language, difficulty, number, sort_order)
                sort_order += 1
