
"""
Eudapolis AI Lesson Seeder.

Architecture:
    CatalogLoader
        -> LessonSeeder
            -> LiteLLMLessonGenerator (Strategy)
            -> LessonValidator
            -> LessonMapper
            -> LessonRepository

The AI generates educational content only.
Simulation impact scores and answer grading are application-owned.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import logging
import math
import os
import random
import re
import tempfile
import time

from collections.abc import Mapping, Sequence
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol

from dotenv import load_dotenv
from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateError
import litellm
from openai import APIConnectionError, APIError
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from backend.models.base import Base
from backend.models.lesson import Lesson
from backend.scripts.seed import seed_database
from backend.utils.catalog import (
    QUESTIONS_PER_LESSON,
    lesson_sort_order,
    validate_catalog,
)
from backend.utils.logging_utils import get_logger
from backend.utils.database import resolve_database_url


# ============================================================
# CONFIGURATION
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

CATALOG_PATH = PROJECT_ROOT / "data" / "seed" / "catalog.json"
LESSON_CACHE_DIR = PROJECT_ROOT / "data" / "seed" / "lessons"
PROMPT_DIR = PROJECT_ROOT / "backend" / "templates" / "lesson_generation"

DEFAULT_MODEL = "gpt-6-luna"
DIFFICULTIES = ("easy", "medium", "hard")
ReasoningEffort = Literal["none", "low", "medium", "high", "xhigh", "max"]

SCENARIOS_PER_CATEGORY = 30

LESSONS_PER_REQUEST = 6
MAX_LESSONS_PER_REQUEST = 10
DEFAULT_WORKERS = 4
MAX_WORKERS = 16

OPTIONS_PER_QUESTION = 4

CORRECT_ANSWER_SCORE = 3

PROMPT_VERSION = "2.0.0"

SUPPORTED_REASONING_EFFORTS: dict[str, ReasoningEffort] = {
    effort: effort
    for effort in ("none", "low", "medium", "high", "xhigh", "max")
}

LANGUAGE_NAMES = {
    "en": "English",
    "vi": "Vietnamese",
}

# Scenario number is a stable curriculum slot. The same slot keeps the same
# conceptual lens across languages and difficulty levels, while the prompt
# scales the depth and constraints to the requested difficulty.
SCENARIO_LENSES = (
    "diagnose the most important service or infrastructure gap",
    "examine who can and cannot access the service, and why",
    "compare population demand with service coverage and capacity",
    "resolve competing land-use needs and neighbouring activities",
    "consider maintenance, operating capacity, and lifecycle planning",
    "protect vulnerable groups and reduce unequal exposure to risk",
    "connect local livelihoods, employment, and economic opportunity",
    "identify environmental externalities and resource pressures",
    "improve connections between places without shifting problems elsewhere",
    "prepare the category's systems for a disruptive hazard or shock",
    "compare prevention, preparedness, response, and recovery",
    "design redundancy and continuity when a critical service fails",
    "strengthen public access, social connection, and neighbourhood life",
    "address affordability, exclusion, and displacement pressures",
    "coordinate institutions, providers, and affected communities",
    "design for people with different ages, abilities, and daily routines",
    "evaluate digital access, data gaps, and risks of exclusion",
    "sequence investment so early decisions do not block later needs",
    "manage the relationship between the urban core and its edges",
    "prioritize fairly under limited land, staff, time, or public funds",
    "trace dependencies between this category and other city systems",
    "anticipate unintended consequences and feedback effects",
    "account for inherited infrastructure and past planning decisions",
    "compare centralized provision with distributed local provision",
    "include residents in diagnosing needs and evaluating alternatives",
    "balance immediate benefits with obligations to future generations",
    "maintain essential services during emergencies and recovery",
    "choose meaningful indicators to monitor service performance",
    "compare alternative strategies using explicit criteria and trade-offs",
    "integrate multiple systems into a long-term city strategy",
)

QUESTION_PAIRS = (
    ("cause-and-effect reasoning", "an applied planning decision"),
    ("conceptual understanding", "a comparison of two plausible approaches"),
    ("risk diagnosis", "a resource-prioritization decision"),
    ("spatial or social equity", "a long-term consequence"),
    ("system dependencies", "an unintended-consequence analysis"),
    ("policy evaluation", "choosing a useful monitoring indicator"),
    ("service coverage", "resilience when a service is disrupted"),
    ("institutional coordination", "community participation in a decision"),
    ("land-use compatibility", "an environmental trade-off"),
    ("intergenerational fairness", "phased implementation over time"),
)


logger = get_logger("backend.scripts.seed_lessons")


def _model_provider(model_name: str) -> str:
    return model_name.split("/", 1)[0] if "/" in model_name else "openai"


# ============================================================
# SETTINGS
# ============================================================

@dataclass(frozen=True)
class Settings:
    openai_api_key: str
    openai_model: str
    reasoning_effort: ReasoningEffort
    openai_timeout: float
    openai_retries: int
    database_url: str | None
    prompt_dir: Path
    openai_max_output_tokens: int

    @classmethod
    def from_env(
        cls,
        *,
        model_override: str | None = None,
        prompt_dir_override: Path | None = None,
        require_database: bool = True,
    ) -> "Settings":
        load_dotenv(override=False)

        api_key = (
            os.getenv("OPEN_AI_KEY")
            or os.getenv("OPENAI_API_KEY")
            or ""
        )

        database_url = resolve_database_url()
        model_name = (model_override or os.getenv("OPENAI_MODEL", DEFAULT_MODEL)).strip()
        if not model_name:
            raise ValueError("OPENAI_MODEL must not be empty")

        if _model_provider(model_name) == "openai" and not api_key:
            raise RuntimeError(
                "OPENAI_API_KEY (or legacy OPEN_AI_KEY) is missing from environment or .env"
            )

        if require_database and not database_url:
            raise RuntimeError(
                "DATABASE_URL is missing from environment or .env"
            )

        configured_effort = os.getenv(
            "OPENAI_REASONING_EFFORT",
            "medium",
        )

        try:
            effort = SUPPORTED_REASONING_EFFORTS[configured_effort]
        except KeyError as error:
            raise ValueError(
                f"Unsupported reasoning effort: {configured_effort}"
            ) from error

        timeout = float(os.getenv("OPENAI_TIMEOUT", "300"))
        retries = int(os.getenv("OPENAI_RETRIES", "3"))
        max_output_tokens = int(os.getenv("OPENAI_MAX_OUTPUT_TOKENS", "32000"))
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("OPENAI_TIMEOUT must be a positive finite number")
        if retries < 0:
            raise ValueError("OPENAI_RETRIES must not be negative")
        if max_output_tokens < 1:
            raise ValueError("OPENAI_MAX_OUTPUT_TOKENS must be positive")

        prompt_dir = prompt_dir_override or Path(
            os.getenv("LESSON_PROMPT_DIR", str(PROMPT_DIR))
        )
        return cls(
            openai_api_key=api_key,
            openai_model=model_name,
            reasoning_effort=effort,
            openai_timeout=timeout,
            openai_retries=retries,
            database_url=database_url,
            prompt_dir=prompt_dir,
            openai_max_output_tokens=max_output_tokens,
        )


# ============================================================
# PYDANTIC OUTPUT SCHEMAS
# ============================================================

class StrictSchema(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


class GeneratedOption(StrictSchema):
    text: str = Field(
        min_length=2,
        max_length=200,
        description="One concise answer option; do not include a letter label.",
    )

    is_correct: bool

    feedback: str = Field(
        min_length=5,
        max_length=500,
        description="Specific educational feedback explaining this option's reasoning or misconception.",
    )


class GeneratedQuestion(StrictSchema):
    prompt: str = Field(
        min_length=10,
        max_length=1000,
        description="A clear multiple-choice question grounded in this lesson.",
    )

    explanation: str = Field(
        min_length=10,
        max_length=1000,
        description="Why the single correct answer is best, linked to the planning principle.",
    )

    options: list[GeneratedOption] = Field(
        min_length=OPTIONS_PER_QUESTION,
        max_length=OPTIONS_PER_QUESTION,
    )

    @model_validator(mode="after")
    def validate_options(self):
        correct_count = sum(
            option.is_correct
            for option in self.options
        )

        if correct_count != 1:
            raise ValueError(
                "Every question must have exactly one correct answer"
            )

        normalized = [
            option.text.casefold().strip()
            for option in self.options
        ]

        if len(normalized) != len(set(normalized)):
            raise ValueError(
                "Question options must be unique"
            )

        return self


class GeneratedScenario(StrictSchema):
    context: str = Field(
        min_length=20,
        max_length=1500,
        description="A concise, human-centered description of the city's relevant conditions and stakeholders.",
    )

    planning_challenge: str = Field(
        min_length=20,
        max_length=1000,
        description="The specific urban problem and competing priorities to resolve.",
    )

    player_task: str = Field(
        min_length=20,
        max_length=1000,
        description="An actionable planning judgment the player must make.",
    )

    constraints: list[str] = Field(
        min_length=2,
        max_length=6,
        description="Distinct land, resource, institutional, social, operational, or environmental constraints.",
    )

    reflection_question: str = Field(
        min_length=10,
        max_length=500,
        description="One open-ended question about trade-offs or long-term consequences.",
    )


class GeneratedLesson(StrictSchema):
    scenario_number: int = Field(ge=1, description="The exact requested scenario number.")

    title: str = Field(
        min_length=5,
        max_length=180,
        description="A distinctive, plain-language title for the lesson.",
    )

    summary: str = Field(
        min_length=20,
        max_length=1000,
        description="An engaging 2-4 sentence explanation of the lesson's central planning idea and why it matters.",
    )

    learning_objectives: list[str] = Field(
        min_length=2,
        max_length=5,
        description="Measurable planning skills the player should demonstrate after the lesson.",
    )

    facts: list[str] = Field(
        min_length=3,
        max_length=6,
        description="Distinct educational facts that explain planning principles and cause-and-effect mechanisms.",
    )

    scenario: GeneratedScenario

    questions: list[GeneratedQuestion] = Field(
        min_length=QUESTIONS_PER_LESSON,
        max_length=QUESTIONS_PER_LESSON,
        description="Exactly two different multiple-choice assessments with four options each.",
    )

    @model_validator(mode="after")
    def validate_lesson(self):
        questions = [
            q.prompt.casefold().strip()
            for q in self.questions
        ]

        if len(questions) != len(set(questions)):
            raise ValueError(
                "Duplicate questions detected"
            )

        return self


class GeneratedLessonBatch(StrictSchema):
    lessons: list[GeneratedLesson] = Field(
        min_length=1,
        max_length=MAX_LESSONS_PER_REQUEST,
        description="One complete lesson for every requested scenario number.",
    )

    @model_validator(mode="after")
    def validate_batch(self):
        numbers = [lesson.scenario_number for lesson in self.lessons]
        if len(numbers) != len(set(numbers)):
            raise ValueError("Scenario numbers must be unique within a batch")
        titles = [re.sub(r"\W+", " ", lesson.title.casefold()).strip() for lesson in self.lessons]
        if len(titles) != len(set(titles)):
            raise ValueError("Lesson titles must be unique within a batch")
        return self


# ============================================================
# DOMAIN OBJECTS
# ============================================================

@dataclass(frozen=True)
class GenerationResult:
    lessons: list[GeneratedLesson]
    response_id: str
    model_name: str
    reasoning_effort: ReasoningEffort
    prompt_hash: str


@dataclass
class PersistenceResult:
    created: int = 0
    updated: int = 0
    skipped: int = 0


@dataclass
class SeedSummary:
    batches: int = 0
    total_batches: int = 0
    generated: int = 0
    created: int = 0
    updated: int = 0
    skipped: int = 0


@dataclass(frozen=True)
class LessonBatch:
    category: dict[str, Any]
    category_index: int
    language_code: str
    difficulty: str
    difficulty_index: int
    scenario_numbers: list[int]


def _catalog_hash(catalog: dict[str, Any]) -> str:
    serialized = json.dumps(
        catalog,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _category_context(category: dict[str, Any], catalog: dict[str, Any]) -> dict[str, Any]:
    return {
        **category,
        "buildings": [
            {"id": building["id"], "en": building["en"], "vi": building["vi"]}
            for building in catalog.get("buildings", [])
            if building["category"] == category["id"]
        ],
        "catalog_schema_version": catalog.get("schemaVersion", "unknown"),
    }


def _generation_category_context(
    category: dict[str, Any],
    language_code: str,
) -> dict[str, Any]:
    """Build a deliberately allowlisted, non-mechanical prompt context.

    Do not pass category impacts, energyCost, indices, building costs,
    capacities, resident counts, unlock data, or building impact vectors.
    Those fields belong to application/simulation logic, not AI-authored text.
    """
    if language_code not in LANGUAGE_NAMES:
        raise ValueError(f"Unsupported language: {language_code}")

    tradeoffs = category.get("tradeoffs") or {}
    return {
        "id": category["id"],
        "name": category[language_code],
        "tradeoff": tradeoffs.get(language_code, ""),
        "available_buildings": [
            {"id": building["id"], "name": building[language_code]}
            for building in category.get("buildings", [])
        ],
    }


def _scenario_blueprints(scenario_numbers: list[int]) -> list[dict[str, Any]]:
    """Assign stable, distinct curriculum lenses to requested scenario slots."""
    blueprints = []
    for number in scenario_numbers:
        if not 1 <= number <= len(SCENARIO_LENSES):
            raise ValueError(
                f"Scenario number {number} is outside the supported range "
                f"1-{len(SCENARIO_LENSES)}"
            )
        question_pair = QUESTION_PAIRS[(number - 1) % len(QUESTION_PAIRS)]
        blueprints.append({
            "scenario_number": number,
            "design_lens": SCENARIO_LENSES[number - 1],
            "question_1_focus": question_pair[0],
            "question_2_focus": question_pair[1],
        })
    return blueprints


class LessonPromptRenderer:
    """Loads, renders, and fingerprints version-controlled Jinja prompts."""

    SYSTEM_TEMPLATE = "system.j2"
    USER_TEMPLATE = "user.j2"

    def __init__(self, template_dir: Path):
        self.template_dir = template_dir.resolve()
        if not self.template_dir.is_dir():
            raise FileNotFoundError(
                f"Lesson prompt directory does not exist: {self.template_dir}"
            )

        self.environment = Environment(
            loader=FileSystemLoader(str(self.template_dir)),
            undefined=StrictUndefined,
            autoescape=False,
            trim_blocks=True,
            lstrip_blocks=True,
            keep_trailing_newline=True,
        )
        try:
            self.system_template = self.environment.get_template(self.SYSTEM_TEMPLATE)
            self.user_template = self.environment.get_template(self.USER_TEMPLATE)
        except TemplateError as error:
            raise RuntimeError(
                f"Unable to load lesson prompt templates from {self.template_dir}: {error}"
            ) from error

        digest = hashlib.sha256()
        # Include code-owned curriculum blueprints and the output contract so
        # cached results become stale when either changes.
        digest.update(json.dumps({
            "scenario_lenses": SCENARIO_LENSES,
            "question_pairs": QUESTION_PAIRS,
            "language_names": LANGUAGE_NAMES,
            "output_schema": GeneratedLessonBatch.model_json_schema(),
        }, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))
        digest.update(b"\0")
        for filename in (self.SYSTEM_TEMPLATE, self.USER_TEMPLATE):
            template_path = self.template_dir / filename
            digest.update(filename.encode("utf-8"))
            digest.update(b"\0")
            digest.update(template_path.read_bytes())
            digest.update(b"\0")
        self.prompt_hash = digest.hexdigest()

    def render(self, payload: dict[str, Any]) -> tuple[str, str]:
        try:
            system_prompt = self.system_template.render().strip()
            user_prompt = self.user_template.render(
                payload_json=json.dumps(payload, ensure_ascii=False, indent=2),
                lesson_count=len(payload["scenario_numbers"]),
            ).strip()
        except TemplateError as error:
            raise LessonGenerationError(f"Unable to render lesson prompt: {error}") from error
        return system_prompt, user_prompt


class LessonGenerationCache:
    def __init__(self, directory: Path):
        self.directory = directory

    def batch_path(
        self,
        language_code: str,
        difficulty: str,
        category_id: str,
        scenario_numbers: list[int],
    ) -> Path:
        return (
            self.directory
            / language_code
            / difficulty
            / f"{category_id}-{scenario_numbers[0]:03d}-{scenario_numbers[-1]:03d}.json"
        )

    def load(
        self,
        *,
        language_code: str,
        difficulty: str,
        category_id: str,
        scenario_numbers: list[int],
        catalog_hash: str,
        prompt_hash: str,
        refresh: bool = False,
        skip_catalog_check: bool = False,
    ) -> GenerationResult | None:
        path = self.batch_path(
            language_code,
            difficulty,
            category_id,
            scenario_numbers,
        )
        if refresh or not path.exists():
            return None

        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            expected_metadata = {
                "cache_version": 2,
                "category_id": category_id,
                "language_code": language_code,
                "difficulty": difficulty,
                "scenario_numbers": scenario_numbers,
            }
            if not skip_catalog_check:
                expected_metadata.update({
                    "catalog_hash": catalog_hash,
                    "prompt_version": PROMPT_VERSION,
                    "prompt_hash": prompt_hash,
                })
            if not isinstance(payload, dict):
                raise ValueError("Cache must contain a JSON object")
            mismatched_metadata = [
                key for key, value in expected_metadata.items()
                if payload.get(key) != value
            ]
            if mismatched_metadata:
                raise ValueError(
                    "Cache metadata mismatch: " + ", ".join(mismatched_metadata)
                )
            lessons = GeneratedLessonBatch.model_validate(
                {"lessons": payload["lessons"]}
            ).lessons
            actual_numbers = [lesson.scenario_number for lesson in lessons]
            if (
                len(actual_numbers) != len(set(actual_numbers))
                or set(actual_numbers) != set(scenario_numbers)
            ):
                raise ValueError("Cached scenarios do not match the requested batch")
            response_id = payload.get("response_id")
            if not isinstance(response_id, str) or not response_id:
                raise ValueError("Cached response ID is missing")
            model_name = payload.get("model_name")
            if not isinstance(model_name, str) or not model_name:
                raise ValueError("Cached model name is missing")
            reasoning_effort = payload.get("reasoning_effort")
            if reasoning_effort not in SUPPORTED_REASONING_EFFORTS:
                raise ValueError("Cached reasoning effort is invalid")
            cached_prompt_hash = payload.get("prompt_hash")
            if not isinstance(cached_prompt_hash, str) or not cached_prompt_hash:
                raise ValueError("Cached prompt hash is missing")
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
            raise RuntimeError(
                f"Invalid lesson cache {path}: {error}. "
                "Use --refresh-cache to regenerate stale prompt/schema content; "
                "--skip-catalog-check bypasses catalog and prompt fingerprints, "
                "but still validates cache identity and lesson structure."
            ) from error

        return GenerationResult(
            lessons=lessons,
            response_id=response_id,
            model_name=model_name,
            reasoning_effort=reasoning_effort,
            prompt_hash=cached_prompt_hash,
        )

    def save(
        self,
        generation: GenerationResult,
        *,
        language_code: str,
        difficulty: str,
        category_id: str,
        scenario_numbers: list[int],
        catalog_hash: str,
    ) -> None:
        path = self.batch_path(
            language_code,
            difficulty,
            category_id,
            scenario_numbers,
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "cache_version": 2,
            "catalog_hash": catalog_hash,
            "category_id": category_id,
            "language_code": language_code,
            "difficulty": difficulty,
            "scenario_numbers": scenario_numbers,
            "model_name": generation.model_name,
            "reasoning_effort": generation.reasoning_effort,
            "prompt_version": PROMPT_VERSION,
            "prompt_hash": generation.prompt_hash,
            "response_id": generation.response_id,
            "lessons": [
                lesson.model_dump(mode="json")
                for lesson in generation.lessons
            ],
        }

        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=path.parent,
                prefix=f".{path.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                json.dump(
                    payload,
                    temporary_file,
                    ensure_ascii=False,
                    indent=2,
                )
                temporary_file.write("\n")
                temporary_file.flush()
                os.fsync(temporary_file.fileno())
            os.replace(temporary_path, path)
        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()


# ============================================================
# STRATEGY PATTERN: CONTENT GENERATOR
# ============================================================

class LessonContentGenerator(Protocol):
    def generate_batch(
        self,
        category: dict[str, Any],
        language_code: str,
        difficulty: str,
        scenario_numbers: list[int],
    ) -> GenerationResult:
        ...


class LessonGenerationError(Exception):
    pass


class LiteLLMLessonGenerator:
    """Generate validated lesson content using LiteLLM's Responses API."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.prompt_renderer = LessonPromptRenderer(settings.prompt_dir)
        self.prompt_hash = self.prompt_renderer.prompt_hash

    def generate_batch(
        self,
        category: dict[str, Any],
        language_code: str,
        difficulty: str,
        scenario_numbers: list[int],
    ) -> GenerationResult:

        if not scenario_numbers:
            raise ValueError("At least one scenario number is required")

        language_name = LANGUAGE_NAMES.get(language_code, language_code)
        category_context = _generation_category_context(category, language_code)
        user_payload = {
            "language_code": language_code,
            "language_name": language_name,
            "difficulty": difficulty,
            "category": category_context,
            "scenario_numbers": scenario_numbers,
            "scenario_blueprints": _scenario_blueprints(scenario_numbers),
            "questions_per_lesson": QUESTIONS_PER_LESSON,
            "options_per_question": OPTIONS_PER_QUESTION,
            "catalog_schema_version": category.get("catalog_schema_version", "unknown"),
        }
        system_prompt, user_prompt = self.prompt_renderer.render(user_payload)

        for attempt in range(self.settings.openai_retries + 1):
            try:
                response = litellm.responses(
                    model=self.settings.openai_model,
                    api_key=(
                        self.settings.openai_api_key
                        if _model_provider(self.settings.openai_model) == "openai"
                        else None
                    ),
                    timeout=self.settings.openai_timeout,
                    max_retries=0,
                    reasoning={
                        "effort": self.settings.reasoning_effort,
                    },
                    input=[
                        {
                            "role": "system",
                            "content": system_prompt,
                        },
                        {
                            "role": "user",
                            "content": user_prompt,
                        },
                    ],
                    text_format=GeneratedLessonBatch,
                    max_output_tokens=self.settings.openai_max_output_tokens,
                )

                if response.status not in (None, "completed"):
                    raise LessonGenerationError(
                        f"Model response did not complete (status: {response.status}). "
                        f"Response ID: {response.id}"
                    )
                if not response.output_text:
                    raise LessonGenerationError(
                        f"Model returned no structured output. "
                        f"Response ID: {response.id}"
                    )
                try:
                    parsed = GeneratedLessonBatch.model_validate_json(response.output_text)
                except ValidationError as error:
                    raise LessonGenerationError(
                        f"Model returned invalid structured output. Response ID: {response.id}"
                    ) from error

                LessonValidator.validate_batch(parsed.lessons, scenario_numbers)

                return GenerationResult(
                    lessons=parsed.lessons,
                    response_id=response.id,
                    model_name=self.settings.openai_model,
                    reasoning_effort=self.settings.reasoning_effort,
                    prompt_hash=self.prompt_hash,
                )

            except APIError as exc:
                status_code = getattr(exc, "status_code", None)
                retryable = (
                    isinstance(exc, APIConnectionError)
                    or status_code in {408, 409, 429}
                    or (isinstance(status_code, int) and status_code >= 500)
                )

                if not retryable:
                    raise

                if attempt >= self.settings.openai_retries:
                    raise LessonGenerationError(
                        f"LiteLLM request failed after "
                        f"{attempt + 1} attempts: {exc}"
                    ) from exc

                delay = min(2 ** attempt, 20) * random.uniform(0.85, 1.15)

                logger.warning(
                    "LiteLLM request failed. Retry %s in %ss: %s",
                    attempt + 1,
                    delay,
                    exc,
                )

                time.sleep(delay)

        raise LessonGenerationError(
            "Unexpected lesson generation failure"
        )


# ============================================================
# CATALOG REPOSITORY
# ============================================================

class CatalogLoader:

    def __init__(self, path: Path):
        self.path = path

    def load(self) -> dict[str, Any]:

        if not self.path.exists():
            raise FileNotFoundError(
                f"Catalog not found: {self.path}"
            )

        catalog = json.loads(
            self.path.read_text(encoding="utf-8")
        )

        validate_catalog(catalog)
        self._validate_generation_catalog(catalog)
        return catalog

    @staticmethod
    def _validate_generation_catalog(catalog: dict[str, Any]) -> None:
        categories = catalog.get("categories")
        buildings = catalog.get("buildings")
        if not isinstance(categories, list) or not categories:
            raise ValueError("Catalog must contain at least one category")
        if not isinstance(buildings, list) or not buildings:
            raise ValueError("Catalog must contain at least one building")

        category_ids = [item.get("id") for item in categories]
        if any(not isinstance(value, str) or not value for value in category_ids):
            raise ValueError("Every catalog category requires a non-empty id")
        if len(category_ids) != len(set(category_ids)):
            raise ValueError("Catalog category ids must be unique")

        dimensions = (catalog.get("impactModel") or {}).get("dimensions")
        if dimensions != ["wellbeing", "wealth", "happiness"]:
            raise ValueError(
                "impactModel.dimensions must be ordered as "
                "wellbeing, wealth, happiness to match Lesson.impact_scores"
            )

        category_by_id = {item["id"]: item for item in categories}
        for index, category in enumerate(categories):
            if category.get("index") != index:
                raise ValueError(
                    f"Category index mismatch for {category['id']}: "
                    f"expected {index}, got {category.get('index')}"
                )
            for language in LANGUAGE_NAMES:
                if not isinstance(category.get(language), str) or not category[language].strip():
                    raise ValueError(f"Missing {language} category label: {category['id']}")
                tradeoff = (category.get("tradeoffs") or {}).get(language)
                if not isinstance(tradeoff, str) or not tradeoff.strip():
                    raise ValueError(f"Missing {language} trade-off: {category['id']}")
            impacts = category.get("impacts")
            if (
                not isinstance(impacts, list)
                or len(impacts) != 3
                or any(type(value) not in (int, float) or not 0 <= value <= 3 for value in impacts)
            ):
                raise ValueError(f"Invalid category impact vector: {category['id']}")

        building_ids = [item.get("id") for item in buildings]
        if any(not isinstance(value, str) or not value for value in building_ids):
            raise ValueError("Every building requires a non-empty id")
        if len(building_ids) != len(set(building_ids)):
            raise ValueError("Catalog building ids must be unique")

        categories_with_buildings: set[str] = set()
        for building in buildings:
            building_id = building["id"]
            category_id = building.get("category")
            category = category_by_id.get(category_id)
            if category is None:
                raise ValueError(f"Unknown category for building {building_id}: {category_id}")
            categories_with_buildings.add(category_id)
            for language in LANGUAGE_NAMES:
                if not isinstance(building.get(language), str) or not building[language].strip():
                    raise ValueError(f"Missing {language} building label: {building_id}")
            for field in ("cost", "capacity", "residents"):
                value = building.get(field)
                if type(value) not in (int, float) or value < 0:
                    raise ValueError(f"Invalid {field} for building {building_id}: {value}")
            impacts = building.get("impacts")
            if (
                not isinstance(impacts, list)
                or len(impacts) != 3
                or any(type(value) not in (int, float) or not -2 <= value <= 3 for value in impacts)
            ):
                raise ValueError(f"Invalid building impact vector: {building_id}")

            if building_id == "home":
                if building.get("unlock") != -1 or building.get("unlockCategoryId") is not None:
                    raise ValueError("The home building must remain always available")
            elif (
                building.get("unlock") != category.get("index")
                or building.get("unlockCategoryId") != category_id
            ):
                raise ValueError(f"Building unlock mapping is inconsistent: {building_id}")

        missing_categories = set(category_ids) - categories_with_buildings
        if missing_categories:
            raise ValueError(
                "Categories without buildings: " + ", ".join(sorted(missing_categories))
            )


# ============================================================
# CONTENT VALIDATION
# ============================================================

class LessonValidator:
    """Application-side checks that complement Structured Outputs."""

    @staticmethod
    def _normalize(value: str) -> str:
        return re.sub(r"\W+", " ", value.casefold(), flags=re.UNICODE).strip()

    @classmethod
    def validate_batch(
        cls,
        lessons: Sequence[GeneratedLesson],
        expected_scenario_numbers: Sequence[int],
    ) -> None:
        actual_numbers = [lesson.scenario_number for lesson in lessons]
        if len(actual_numbers) != len(set(actual_numbers)):
            raise ValueError("Duplicate scenario numbers in generated batch")
        if set(actual_numbers) != set(expected_scenario_numbers):
            raise ValueError("Generated scenario numbers do not match the request")

        normalized_titles = [cls._normalize(lesson.title) for lesson in lessons]
        if len(normalized_titles) != len(set(normalized_titles)):
            raise ValueError("Duplicate lesson titles in generated batch")

        for lesson in lessons:
            cls.validate(lesson, lesson.scenario_number)

    @classmethod
    def validate(
        cls,
        lesson: GeneratedLesson,
        scenario_number: int,
    ) -> None:
        if lesson.scenario_number != scenario_number:
            raise ValueError(f"Unexpected scenario number: {lesson.scenario_number}")
        if not 2 <= len(lesson.learning_objectives) <= 5:
            raise ValueError("A lesson must contain 2-5 learning objectives")
        if not 3 <= len(lesson.facts) <= 6:
            raise ValueError("A lesson must contain 3-6 educational facts")
        if len(lesson.scenario.constraints) < 2:
            raise ValueError("A scenario must contain at least two constraints")
        if len(lesson.questions) != QUESTIONS_PER_LESSON:
            raise ValueError("Invalid question count")

        for field, values in (
            ("Learning objectives", lesson.learning_objectives),
            ("Facts", lesson.facts),
            ("Constraints", lesson.scenario.constraints),
        ):
            if any(not value.strip() for value in values):
                raise ValueError(f"{field} must not be empty")

        fact_text = [cls._normalize(value) for value in lesson.facts]
        if len(fact_text) != len(set(fact_text)):
            raise ValueError(f"Duplicate educational facts in lesson {scenario_number}")

        constraint_text = [cls._normalize(value) for value in lesson.scenario.constraints]
        if len(constraint_text) != len(set(constraint_text)):
            raise ValueError(f"Duplicate constraints in lesson {scenario_number}")

        question_text = [cls._normalize(question.prompt) for question in lesson.questions]
        if len(question_text) != len(set(question_text)):
            raise ValueError(f"Duplicate questions in lesson {scenario_number}")

        for question in lesson.questions:
            if len(question.options) != OPTIONS_PER_QUESTION:
                raise ValueError("Invalid option count")
            option_text = [cls._normalize(option.text) for option in question.options]
            if len(option_text) != len(set(option_text)):
                raise ValueError("Question options must be distinct")
            if sum(option.is_correct for option in question.options) != 1:
                raise ValueError("A question must have exactly one correct answer")
            feedback_text = [cls._normalize(option.feedback) for option in question.options]
            if len(feedback_text) != len(set(feedback_text)):
                raise ValueError("Each answer option must have distinct feedback")


# ============================================================
# IMPACT SCORE MAPPER
# ============================================================

class ImpactScoreMapper:

    FIELDS = (
        "wellbeing",
        "wealth",
        "happiness",
    )

    @classmethod
    def map(cls, raw: Any) -> dict[str, float]:

        if isinstance(raw, Mapping):
            values = {
                name: raw.get(name)
                for name in cls.FIELDS
            }

        elif (
            isinstance(raw, Sequence)
            and not isinstance(raw, (str, bytes))
            and len(raw) == 3
        ):
            values = dict(zip(cls.FIELDS, raw))

        else:
            raise ValueError(
                "Impacts must be a mapping or a three-item sequence"
            )

        scores: dict[str, float] = {}
        for name, value in values.items():

            if (
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or not math.isfinite(value)
            ):
                raise ValueError(
                    f"Invalid impact score: {name}={value}"
                )
            scores[name] = float(value)

        # Never use values produced by the AI.
        return scores


# ============================================================
# LESSON MAPPER
# ============================================================

class LessonMapper:
    """
    Converts AI domain objects into database entities.

    Public lesson content and private answer keys are separated.
    """

    OPTION_IDS = ("a", "b", "c", "d")

    def to_entity(
        self,
        draft: GeneratedLesson,
        category: dict[str, Any],
        language_code: str,
        difficulty: str,
        sort_order: int,
        model_name: str,
        response_id: str,
        prompt_hash: str,
        publish: bool,
    ) -> Lesson:

        category_id = str(category["id"])

        key = (
            f"{category_id}-{difficulty}-"
            f"{draft.scenario_number:03d}"
        )

        if len(key) > 80:
            raise ValueError(
                f"Lesson key exceeds 80 characters: {key}"
            )

        subject = category[language_code]

        public_questions = []
        private_questions = []

        for question_index, question in enumerate(
            draft.questions,
            start=1,
        ):

            question_id = f"{key}-q{question_index:02d}"

            # Deterministically shuffle answer options.
            seed = hashlib.sha256(
                f"{key}:{question_index}".encode()
            ).digest()

            rng = random.Random(
                int.from_bytes(seed[:8], "big")
            )

            shuffled_options = list(question.options)
            rng.shuffle(shuffled_options)

            public_options = []
            option_feedback = {}
            correct_option_id = None

            for option_id, option in zip(
                self.OPTION_IDS,
                shuffled_options,
            ):

                public_options.append({
                    "id": option_id,
                    "text": option.text,
                })

                option_feedback[option_id] = option.feedback

                if option.is_correct:
                    correct_option_id = option_id

            if correct_option_id is None:
                raise ValueError(
                    f"No correct answer for {question_id}"
                )

            public_questions.append({
                "id": question_id,
                "prompt": question.prompt,
                "options": public_options,
            })

            private_questions.append({
                "id": question_id,
                "correct_option_id": correct_option_id,
                "explanation": question.explanation,
                "option_feedback": option_feedback,
                "correct_answer_score": CORRECT_ANSWER_SCORE,
            })

        content = {
            "schema_version": 1,
            "id": key,
            "subject": subject,
            "summary": draft.summary,
            "learning_objectives": draft.learning_objectives,
            "facts": draft.facts,
            "scenario": draft.scenario.model_dump(),
            "questions": public_questions,
        }

        answer_key = {
            "schema_version": 1,
            "questions": private_questions,
        }

        metadata = {
            "source": "ai_generation",
            "category_id": category_id,
            "unlock_category_id": category_id,
            "scenario_number": draft.scenario_number,
            "generator": {
                "provider": _model_provider(model_name),
                "model": model_name,
                "response_id": response_id,
                "prompt_version": PROMPT_VERSION,
                "prompt_hash": prompt_hash,
            },
            "review_status": (
                "approved" if publish else "pending"
            ),
        }

        return Lesson(
            key=key,
            language_code=language_code,
            title=draft.title,
            difficulty=difficulty,
            creator_type="ai",
            creator_id=model_name,
            impact_scores=ImpactScoreMapper.map(
                category["impacts"]
            ),
            content_json=content,
            answer_key_json=answer_key,
            metadata_json=metadata,
            status="published" if publish else "draft",
            sort_order=sort_order,
        )


# ============================================================
# REPOSITORY PATTERN
# ============================================================

class LessonRepository:
    """
    SQLAlchemy persistence layer.

    Default behavior:
    - Insert new AI lessons.
    - Never overwrite human lessons.
    - Never overwrite existing lessons unless --force.
    - --force updates existing AI lessons in any status.
    """

    def __init__(self, session_factory):
        self.session_factory = session_factory

    @staticmethod
    def copy_entity(
        source: Lesson,
        target: Lesson,
    ) -> None:

        fields = (
            "title",
            "difficulty",
            "creator_type",
            "creator_id",
            "impact_scores",
            "content_json",
            "answer_key_json",
            "metadata_json",
            "status",
            "sort_order",
        )

        for field in fields:
            setattr(
                target,
                field,
                getattr(source, field),
            )

    def persist_batch(
        self,
        records: list[Lesson],
        force: bool = False,
    ) -> PersistenceResult:

        result = PersistenceResult()

        if not records:
            return result

        keys_by_language: dict[str, set[str]] = {}
        for record in records:
            language_keys = keys_by_language.setdefault(
                record.language_code,
                set(),
            )
            if record.key in language_keys:
                raise ValueError(
                    f"Duplicate lesson in persistence batch: "
                    f"{record.language_code}/{record.key}"
                )
            language_keys.add(record.key)

        with self.session_factory() as session:

            try:
                existing_by_key = {
                    (record.language_code, record.key): record
                    for language_code, keys in keys_by_language.items()
                    for record in session.scalars(
                        select(Lesson).where(
                            Lesson.language_code == language_code,
                            Lesson.key.in_(keys),
                        )
                    )
                }

                for record in records:

                    existing = existing_by_key.get(
                        (record.language_code, record.key)
                    )

                    if existing is None:
                        session.add(record)
                        result.created += 1
                        continue

                    can_update = (
                        force
                        and existing.creator_type == "ai"
                    )

                    if can_update:
                        self.copy_entity(
                            record,
                            existing,
                        )
                        result.updated += 1
                    else:
                        result.skipped += 1

                session.flush()
                session.commit()

                return result

            except Exception:
                session.rollback()
                raise


# ============================================================
# SEEDER SERVICE / ORCHESTRATOR
# ============================================================

class LessonSeeder:
    """Generate lesson batches concurrently and commit each completed batch."""

    def __init__(
        self,
        generator: LessonContentGenerator,
        repository: LessonRepository,
        mapper: LessonMapper,
        cache: LessonGenerationCache,
        model_name: str,
        reasoning_effort: ReasoningEffort,
    ):

        self.generator = generator
        self.repository = repository
        self.mapper = mapper
        self.cache = cache
        self.model_name = model_name
        self.reasoning_effort: ReasoningEffort = reasoning_effort

        self.validator = LessonValidator()

    def run(
        self,
        catalog: dict[str, Any],
        languages: list[str],
        scenarios_per_category: int = SCENARIOS_PER_CATEGORY,
        batch_size: int = LESSONS_PER_REQUEST,
        publish: bool = False,
        force: bool = False,
        dry_run: bool = False,
        max_batches: int | None = None,
        refresh_cache: bool = False,
        skip_catalog_check: bool = False,
        workers: int = DEFAULT_WORKERS,
    ) -> SeedSummary:
        if not 1 <= scenarios_per_category <= len(SCENARIO_LENSES):
            raise ValueError(
                f"Scenario count must be between 1 and {len(SCENARIO_LENSES)} "
                "because each scenario number maps to a distinct curriculum lens"
            )
        if not 1 <= batch_size <= MAX_LESSONS_PER_REQUEST:
            raise ValueError(f"Batch size must be between 1 and {MAX_LESSONS_PER_REQUEST}")
        if not languages or len(languages) != len(set(languages)):
            raise ValueError("Languages must be non-empty and unique")
        unsupported_languages = sorted(set(languages) - set(LANGUAGE_NAMES))
        if unsupported_languages:
            raise ValueError(
                "Unsupported languages: " + ", ".join(unsupported_languages)
            )
        if max_batches is not None and max_batches < 1:
            raise ValueError("Maximum batches must be positive")
        if not 1 <= workers <= MAX_WORKERS:
            raise ValueError(f"Workers must be between 1 and {MAX_WORKERS}")

        categories = [_category_context(category, catalog) for category in catalog["categories"]]
        category_ids = [category["id"] for category in categories]
        if not categories or len(category_ids) != len(set(category_ids)):
            raise ValueError("Catalog categories must be non-empty and unique")
        for language in languages:
            for category in categories:
                if not category.get(language):
                    raise ValueError(f"Missing translation: {category['id']} / {language}")

        category_count = len(categories)
        religion_index = next((i for i, category in enumerate(categories)
                               if category["id"] == "religion"), None)
        if religion_index is not None and scenarios_per_category > SCENARIOS_PER_CATEGORY:
            raise ValueError(f"Scenario count cannot exceed {SCENARIOS_PER_CATEGORY} with religion lessons")
        total_batches = (
            len(languages)
            * len(DIFFICULTIES)
            * category_count
            * math.ceil(scenarios_per_category / batch_size)
        )
        summary = SeedSummary(total_batches=total_batches)
        if skip_catalog_check:
            logger.warning(
                "Skipping lesson cache catalog and prompt fingerprint checks; "
                "reused lessons may reflect older catalog or prompt content."
            )
        catalog_hash = _catalog_hash(catalog)
        batches = (
            LessonBatch(
                category=category,
                category_index=category_index,
                language_code=language,
                difficulty=difficulty,
                difficulty_index=difficulty_index,
                scenario_numbers=list(range(start, min(start + batch_size, scenarios_per_category + 1))),
            )
            for language in languages
            for difficulty_index, difficulty in enumerate(DIFFICULTIES)
            for category_index, category in enumerate(categories)
            for start in range(1, scenarios_per_category + 1, batch_size)
        )
        batches = iter(itertools.islice(batches, max_batches)) if max_batches else iter(batches)
        failure: Exception | None = None

        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="lesson") as executor:
            pending: dict[Future[list[Lesson]], LessonBatch] = {}

            def submit_next() -> bool:
                batch = next(batches, None)
                if batch is None:
                    return False
                future = executor.submit(
                    self._prepare_batch, batch, catalog_hash, scenarios_per_category,
                    category_count, publish, refresh_cache, religion_index,
                    skip_catalog_check,
                )
                pending[future] = batch
                return True

            for _ in range(workers):
                if not submit_next():
                    break

            while pending:
                completed, _ = wait(pending, return_when=FIRST_COMPLETED)
                for future in completed:
                    batch = pending.pop(future)
                    try:
                        records = future.result()
                        if not dry_run:
                            persisted = self.repository.persist_batch(records, force=force)
                            summary.created += persisted.created
                            summary.updated += persisted.updated
                            summary.skipped += persisted.skipped
                        summary.generated += len(records)
                        summary.batches += 1
                        logger.info(
                            "Batch completed: category=%s language=%s difficulty=%s "
                            "scenarios=%s (%d/%d batches)",
                            batch.category["id"], batch.language_code, batch.difficulty,
                            batch.scenario_numbers, summary.batches, total_batches,
                        )
                    except Exception as error:
                        logger.exception(
                            "Batch failed: category=%s language=%s difficulty=%s scenarios=%s",
                            batch.category["id"], batch.language_code, batch.difficulty,
                            batch.scenario_numbers,
                        )
                        if failure is None:
                            failure = error
                if failure is None:
                    while len(pending) < workers and submit_next():
                        pass

        if failure is not None:
            raise failure
        if summary.batches < total_batches:
            logger.info("Stopped after %d batches; rerun to resume.", summary.batches)
        return summary

    def _prepare_batch(
        self,
        batch: LessonBatch,
        catalog_hash: str,
        scenarios_per_category: int,
        category_count: int,
        publish: bool,
        refresh_cache: bool,
        religion_index: int | None = None,
        skip_catalog_check: bool = False,
    ) -> list[Lesson]:
        """Load or generate, validate and cache a single batch."""
        cache_args = {
            "language_code": batch.language_code,
            "difficulty": batch.difficulty,
            "category_id": batch.category["id"],
            "scenario_numbers": batch.scenario_numbers,
            "catalog_hash": catalog_hash,
        }
        expected_prompt_hash = getattr(self.generator, "prompt_hash", "")
        generation = self.cache.load(
            **cache_args,
            prompt_hash=expected_prompt_hash,
            refresh=refresh_cache,
            skip_catalog_check=skip_catalog_check,
        )
        cached = generation is not None
        if generation is None:
            logger.info(
                "Requesting category=%s language=%s difficulty=%s scenarios=%s",
                batch.category["id"], batch.language_code, batch.difficulty, batch.scenario_numbers,
            )
            generation = self.generator.generate_batch(
                category=batch.category,
                language_code=batch.language_code,
                difficulty=batch.difficulty,
                scenario_numbers=batch.scenario_numbers,
            )

        try:
            self.validator.validate_batch(generation.lessons, batch.scenario_numbers)
        except ValueError as error:
            raise LessonGenerationError(str(error)) from error
        drafts = {draft.scenario_number: draft for draft in generation.lessons}
        if not cached and generation.model_name != self.model_name:
            raise LessonGenerationError("Generated batch model does not match cache model")

        records = []
        for scenario_number in batch.scenario_numbers:
            draft = drafts[scenario_number]
            self.validator.validate(draft, scenario_number)
            sort_order = lesson_sort_order(
                batch.category_index, category_count, batch.difficulty_index,
                scenario_number - 1,
                SCENARIOS_PER_CATEGORY if religion_index is not None else scenarios_per_category,
                religion_index,
            )
            records.append(self.mapper.to_entity(
                draft=draft,
                category=batch.category,
                language_code=batch.language_code,
                difficulty=batch.difficulty,
                sort_order=sort_order,
                model_name=generation.model_name,
                response_id=generation.response_id,
                prompt_hash=generation.prompt_hash,
                publish=publish,
            ))
        if not cached:
            self.cache.save(generation, **cache_args)
        return records


# ============================================================
# CLI
# ============================================================

def update_lesson_cache_file(
    target_path: Path,
    catalog: dict[str, Any],
    generator: LessonContentGenerator,
    cache: LessonGenerationCache,
) -> Path:
    """Regenerate one existing lesson cache file without touching the database."""
    cache_root = cache.directory.resolve()
    resolved_path = target_path.resolve()
    if not resolved_path.is_file():
        raise FileNotFoundError(f"Lesson cache file not found: {resolved_path}")

    try:
        relative_path = resolved_path.relative_to(cache_root)
    except ValueError as error:
        raise ValueError(f"Update target must be inside {cache_root}") from error

    if len(relative_path.parts) != 3:
        raise ValueError("Update target must be <language>/<difficulty>/<batch>.json")

    language_code, difficulty, filename = relative_path.parts
    match = re.fullmatch(r"(.+)-(\d{3})-(\d{3})\.json", filename)
    if match is None:
        raise ValueError(f"Invalid lesson cache filename: {filename}")

    category_id, first_scenario, last_scenario = match.groups()
    scenario_numbers = list(range(int(first_scenario), int(last_scenario) + 1))
    if (
        difficulty not in DIFFICULTIES
        or not scenario_numbers
        or scenario_numbers[0] < 1
        or scenario_numbers[-1] > SCENARIOS_PER_CATEGORY
        or len(scenario_numbers) > MAX_LESSONS_PER_REQUEST
    ):
        raise ValueError(f"Invalid lesson batch in update target: {filename}")

    expected_path = cache.batch_path(
        language_code,
        difficulty,
        category_id,
        scenario_numbers,
    ).resolve()
    if resolved_path != expected_path:
        raise ValueError(f"Update target is not a canonical lesson cache path: {resolved_path}")

    category = next(
        (item for item in catalog["categories"] if item["id"] == category_id),
        None,
    )
    if category is None:
        raise ValueError(f"Category is not present in the catalog: {category_id}")
    if not category.get(language_code):
        raise ValueError(f"Missing translation: {category_id} / {language_code}")

    generation = generator.generate_batch(
        category=_category_context(category, catalog),
        language_code=language_code,
        difficulty=difficulty,
        scenario_numbers=scenario_numbers,
    )
    drafts = {lesson.scenario_number: lesson for lesson in generation.lessons}
    if len(drafts) != len(generation.lessons) or set(drafts) != set(scenario_numbers):
        raise LessonGenerationError("Unexpected generated scenario numbers")

    validator = LessonValidator()
    validator.validate_batch(generation.lessons, scenario_numbers)

    cache.save(
        generation,
        language_code=language_code,
        difficulty=difficulty,
        category_id=category_id,
        scenario_numbers=scenario_numbers,
        catalog_hash=_catalog_hash(catalog),
    )
    return resolved_path


def build_argument_parser() -> argparse.ArgumentParser:

    parser = argparse.ArgumentParser(
        description="Generate and seed Eudapolis AI lessons"
    )

    def worker_count(value: str) -> int:
        try:
            count = int(value)
        except ValueError as error:
            raise argparse.ArgumentTypeError("Workers must be an integer") from error
        if not 1 <= count <= MAX_WORKERS:
            raise argparse.ArgumentTypeError(f"Workers must be between 1 and {MAX_WORKERS}")
        return count

    parser.add_argument(
        "--languages",
        nargs="+",
        default=["en", "vi"],
    )

    parser.add_argument(
        "--model",
        help=f"Override OPENAI_MODEL; use provider/model for other LiteLLM providers (default: {DEFAULT_MODEL})",
    )

    parser.add_argument(
        "--prompt-dir",
        type=Path,
        default=None,
        help="Directory containing system.j2 and user.j2",
    )

    parser.add_argument(
        "--update",
        type=Path,
        help="Regenerate one existing lesson cache file and exit without database writes",
    )

    parser.add_argument(
        "--scenarios",
        type=int,
        default=SCENARIOS_PER_CATEGORY,
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=LESSONS_PER_REQUEST,
    )

    parser.add_argument(
        "--workers",
        type=worker_count,
        default=DEFAULT_WORKERS,
        help=f"Concurrent lesson requests (1-{MAX_WORKERS}; default: {DEFAULT_WORKERS})",
    )

    parser.add_argument(
        "--publish",
        action="store_true",
        help="Publish lessons instead of saving them as drafts",
    )

    parser.add_argument(
        "--force",
        action="store_true",
        help="Replace existing AI-generated lessons, including published lessons",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate and cache lesson batches without writing to PostgreSQL",
    )

    parser.add_argument(
        "--max-batches",
        type=int,
        default=None,
        help="Process at most this many batches; completed batches are committed unless --dry-run",
    )

    parser.add_argument(
        "--refresh-cache",
        action="store_true",
        help="Regenerate cached batches (incurs new model requests)",
    )

    parser.add_argument(
        "--skip-catalog-check",
        action="store_true",
        help=(
            "Reuse structurally valid caches despite stale catalog or prompt "
            "fingerprints; missing caches still generate"
        ),
    )

    parser.add_argument(
        "--catalog",
        type=Path,
        default=CATALOG_PATH,
    )

    return parser


def main() -> None:

    logging.basicConfig(
        level=logging.INFO,
        format=(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
        ),
    )

    parser = build_argument_parser()
    args = parser.parse_args()
    if os.getenv("EUDAPOLIS_SEED_WRAPPER") != "1":
        raise SystemExit("Run lesson seeding with ./seed_data.sh.")

    settings = Settings.from_env(
        model_override=args.model,
        prompt_dir_override=args.prompt_dir,
        require_database=(args.update is None and not args.dry_run),
    )

    logger.info(
        "Starting Eudapolis lesson generator using %s",
        settings.openai_model,
    )

    catalog = CatalogLoader(args.catalog).load()
    cache = LessonGenerationCache(LESSON_CACHE_DIR)
    generator = LiteLLMLessonGenerator(settings)

    if args.update is not None:
        if (
            args.publish
            or args.force
            or args.dry_run
            or args.max_batches is not None
            or args.refresh_cache
            or args.skip_catalog_check
        ):
            parser.error("--update cannot be combined with seeding options")
        updated_path = update_lesson_cache_file(
            args.update,
            catalog,
            generator,
            cache,
        )
        logger.info("Updated lesson cache %s with model %s", updated_path, settings.openai_model)
        return

    engine = None
    if args.dry_run:
        # LessonSeeder never calls persist_batch in dry-run mode, so no DB
        # connection or DATABASE_URL is required for a true cache-only run.
        session_factory = None
    else:
        if settings.database_url is None:
            raise RuntimeError("DATABASE_URL is missing from environment or .env")
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        session_factory = sessionmaker(
            bind=engine,
            expire_on_commit=False,
            class_=Session,
        )

    seeder = LessonSeeder(
        generator=generator,
        repository=LessonRepository(session_factory),
        mapper=LessonMapper(),
        cache=cache,
        model_name=settings.openai_model,
        reasoning_effort=settings.reasoning_effort,
    )

    try:
        if not args.dry_run:
            Base.metadata.create_all(engine)
            with session_factory() as session:
                seed_database(session)

        summary = seeder.run(
            catalog=catalog,
            languages=args.languages,
            scenarios_per_category=args.scenarios,
            batch_size=args.batch_size,
            publish=args.publish,
            force=args.force,
            dry_run=args.dry_run,
            max_batches=args.max_batches,
            refresh_cache=args.refresh_cache,
            skip_catalog_check=args.skip_catalog_check,
            workers=args.workers,
        )
        if args.dry_run:
            logger.info("Cache-only run finished; PostgreSQL was not accessed or modified.")
        _log_summary(summary)

    finally:
        if engine is not None:
            engine.dispose()


def _log_summary(summary: SeedSummary) -> None:
    logger.info("=" * 60)
    logger.info("EUDAPOLIS LESSON SEED SUMMARY")
    logger.info("=" * 60)
    logger.info("Batches:   %d/%d", summary.batches, summary.total_batches)
    logger.info("Generated: %d", summary.generated)
    logger.info("Created:   %d", summary.created)
    logger.info("Updated:   %d", summary.updated)
    logger.info("Skipped:   %d", summary.skipped)
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
