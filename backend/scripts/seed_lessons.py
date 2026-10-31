
"""
Eudapolis AI Lesson Seeder.

Architecture:
    CatalogLoader
        -> LessonSeeder
            -> OpenAILessonGenerator (Strategy)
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
from openai import OpenAI, APIConnectionError, APIStatusError
from pydantic import BaseModel, ConfigDict, Field, model_validator

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from backend.models.base import Base
from backend.models.lesson import Lesson
from backend.scripts.seed import seed_database


# ============================================================
# CONFIGURATION
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

CATALOG_PATH = PROJECT_ROOT / "data" / "seed" / "catalog.json"
LESSON_CACHE_DIR = PROJECT_ROOT / "data" / "seed" / "lessons"

DIFFICULTIES = ("easy", "medium", "hard")
ReasoningEffort = Literal["none", "low", "medium", "high", "xhigh", "max"]

SCENARIOS_PER_TOPIC = 30

LESSONS_PER_REQUEST = 10
DEFAULT_WORKERS = 5
MAX_WORKERS = 16

QUESTIONS_PER_LESSON = 2

OPTIONS_PER_QUESTION = 4

CORRECT_ANSWER_SCORE = 3

PROMPT_VERSION = "1.0.0"

SUPPORTED_REASONING_EFFORTS: dict[str, ReasoningEffort] = {
    effort: effort
    for effort in ("none", "low", "medium", "high", "xhigh", "max")
}

LANGUAGE_NAMES = {
    "en": "English",
    "vi": "Vietnamese",
}


logger = logging.getLogger("eudapolis.lesson_seeder")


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
    database_url: str

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()

        api_key = (
            os.getenv("OPEN_AI_KEY")
            or os.getenv("OPENAI_API_KEY")
        )

        database_url = os.getenv("DATABASE_URL")

        if not api_key:
            raise RuntimeError(
                "OPEN_AI_KEY is missing from environment or .env"
            )

        if not database_url:
            raise RuntimeError(
                "DATABASE_URL is missing from environment or .env"
            )

        configured_effort = os.getenv(
            "OPENAI_REASONING_EFFORT",
            "low",
        )

        try:
            effort = SUPPORTED_REASONING_EFFORTS[configured_effort]
        except KeyError as error:
            raise ValueError(
                f"Unsupported reasoning effort: {configured_effort}"
            ) from error

        timeout = float(os.getenv("OPENAI_TIMEOUT", "120"))
        retries = int(os.getenv("OPENAI_RETRIES", "3"))
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("OPENAI_TIMEOUT must be a positive finite number")
        if retries < 0:
            raise ValueError("OPENAI_RETRIES must not be negative")

        return cls(
            openai_api_key=api_key,
            openai_model=os.getenv(
                "OPENAI_MODEL",
                "gpt-6-luna",
            ),
            reasoning_effort=effort,
            openai_timeout=timeout,
            openai_retries=retries,
            database_url=database_url,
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
    )

    is_correct: bool

    feedback: str = Field(
        min_length=5,
        max_length=500,
    )


class GeneratedQuestion(StrictSchema):
    prompt: str = Field(
        min_length=10,
        max_length=1000,
    )

    explanation: str = Field(
        min_length=10,
        max_length=1000,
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
    )

    planning_challenge: str = Field(
        min_length=20,
        max_length=1000,
    )

    player_task: str = Field(
        min_length=20,
        max_length=1000,
    )

    constraints: list[str] = Field(
        min_length=2,
        max_length=6,
    )

    reflection_question: str = Field(
        min_length=10,
        max_length=500,
    )


class GeneratedLesson(StrictSchema):
    scenario_number: int = Field(ge=1)

    title: str = Field(
        min_length=5,
        max_length=180,
    )

    summary: str = Field(
        min_length=20,
        max_length=1000,
    )

    learning_objectives: list[str] = Field(
        min_length=2,
        max_length=5,
    )

    facts: list[str] = Field(
        min_length=3,
        max_length=6,
    )

    scenario: GeneratedScenario

    questions: list[GeneratedQuestion] = Field(
        min_length=QUESTIONS_PER_LESSON,
        max_length=QUESTIONS_PER_LESSON,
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
        max_length=10,
    )


# ============================================================
# DOMAIN OBJECTS
# ============================================================

@dataclass(frozen=True)
class GenerationResult:
    lessons: list[GeneratedLesson]
    response_id: str
    model_name: str
    reasoning_effort: ReasoningEffort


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
    topic: dict[str, Any]
    topic_index: int
    language_code: str
    difficulty: str
    difficulty_index: int
    scenario_numbers: list[int]


class LessonGenerationCache:
    def __init__(self, directory: Path):
        self.directory = directory

    def batch_path(
        self,
        language_code: str,
        difficulty: str,
        topic_id: str,
        scenario_numbers: list[int],
    ) -> Path:
        return (
            self.directory
            / language_code
            / difficulty
            / f"{topic_id}-{scenario_numbers[0]:03d}-{scenario_numbers[-1]:03d}.json"
        )

    def load(
        self,
        *,
        language_code: str,
        difficulty: str,
        topic_id: str,
        scenario_numbers: list[int],
        catalog_hash: str,
        model_name: str,
        reasoning_effort: ReasoningEffort,
        refresh: bool = False,
    ) -> GenerationResult | None:
        path = self.batch_path(
            language_code,
            difficulty,
            topic_id,
            scenario_numbers,
        )
        if refresh or not path.exists():
            return None

        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            expected_metadata = {
                "cache_version": 1,
                "catalog_hash": catalog_hash,
                "topic_id": topic_id,
                "language_code": language_code,
                "difficulty": difficulty,
                "scenario_numbers": scenario_numbers,
                "model_name": model_name,
                "reasoning_effort": reasoning_effort,
                "prompt_version": PROMPT_VERSION,
            }
            if not isinstance(payload, dict) or any(
                payload.get(key) != value
                for key, value in expected_metadata.items()
            ):
                raise ValueError("Cache metadata does not match this generation")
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
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
            raise RuntimeError(
                f"Invalid lesson cache {path}: {error}. "
                "Use --refresh-cache to replace it."
            ) from error

        return GenerationResult(
            lessons=lessons,
            response_id=response_id,
            model_name=model_name,
            reasoning_effort=reasoning_effort,
        )

    def save(
        self,
        generation: GenerationResult,
        *,
        language_code: str,
        difficulty: str,
        topic_id: str,
        scenario_numbers: list[int],
        catalog_hash: str,
    ) -> None:
        path = self.batch_path(
            language_code,
            difficulty,
            topic_id,
            scenario_numbers,
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "cache_version": 1,
            "catalog_hash": catalog_hash,
            "topic_id": topic_id,
            "language_code": language_code,
            "difficulty": difficulty,
            "scenario_numbers": scenario_numbers,
            "model_name": generation.model_name,
            "reasoning_effort": generation.reasoning_effort,
            "prompt_version": PROMPT_VERSION,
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
        topic: dict[str, Any],
        language_code: str,
        difficulty: str,
        scenario_numbers: list[int],
    ) -> GenerationResult:
        ...


class LessonGenerationError(Exception):
    pass


class OpenAILessonGenerator:
    """
    Concrete generator implementation using OpenAI Responses API.

    The generator returns structured Pydantic objects,
    never unvalidated raw JSON.
    """

    SYSTEM_PROMPT = """
You are the senior curriculum designer for Eudapolis.

Eudapolis is an educational city-planning simulation game.

Players:
- Learn urban planning and sustainable development.
- Place buildings and develop city infrastructure.
- Manage land use, services, housing and transportation.
- Test their cities over a century of population growth,
  economic changes and unexpected shocks.

YOUR RESPONSIBILITIES:

1. Generate high-quality educational lessons.
2. Explain real urban planning concepts in accessible language.
3. Create realistic, interesting city-planning scenarios.
4. Generate meaningful multiple-choice exercises.
5. Localize all content naturally into the requested language.

LESSON DESIGN:

Each lesson must contain:
- A meaningful title.
- A concise educational summary.
- Two to five learning objectives.
- Three to six educational facts.
- A playable planning scenario.
- Exactly two multiple-choice questions.

SCENARIO DESIGN:

Each scenario needs:
- Context describing the city situation.
- A specific planning challenge.
- A clear task for the player.
- At least two constraints.
- One reflection question.

QUESTION DESIGN:

Every question must have:
- A clear, unambiguous question.
- Exactly four distinct answer options.
- Exactly one correct answer.
- A meaningful explanation.
- Individual feedback for every answer option.

Difficulty:

EASY:
Introduce fundamental concepts and simple decisions.

MEDIUM:
Introduce competing priorities, limited resources,
constraints and planning trade-offs.

HARD:
Introduce multiple interacting constraints,
long-term consequences, resilience and complex decisions.

IMPORTANT RULES:

- Every lesson must be different, not a rewritten copy.
- Every lesson in one batch must have a different scenario.
- Do not generate repetitive generic questions.
- Questions must test understanding, not memorization alone.
- Avoid unsupported real-world statistics.
- Clearly treat hypothetical quantities as illustrative.
- Do not invent Eudapolis building mechanics, construction
  prices, simulation formulas or scoring rules.
- Do not calculate numerical Wellbeing, Wealth or Happiness.
- Do not assign simulation impact scores or player rewards.
- These outcomes and scoring rules belong to the game server.
- Never claim that a particular building automatically
  increases a server-calculated metric by a specific amount.
- Return all user-facing strings in the requested language.
- Do not mix languages.
- Follow the supplied topic as the authoritative curriculum scope.

Return only the structured output matching the supplied schema.
"""

    def __init__(self, settings: Settings):
        self.settings = settings

        self.client = OpenAI(
            api_key=settings.openai_api_key,
            timeout=settings.openai_timeout,
            # Retry policy is implemented below.
            max_retries=0,
        )

    def generate_batch(
        self,
        topic: dict[str, Any],
        language_code: str,
        difficulty: str,
        scenario_numbers: list[int],
    ) -> GenerationResult:

        language_name = LANGUAGE_NAMES.get(
            language_code,
            language_code,
        )

        # The model must never generate or modify impact scores.
        topic_context = {
            key: value
            for key, value in topic.items()
            if key.lower() not in {
                "impacts",
                "impact_scores",
            }
        }

        user_payload = {
            "language_code": language_code,
            "language_name": language_name,
            "difficulty": difficulty,
            "topic": topic_context,
            "scenario_numbers": scenario_numbers,
            "questions_per_lesson": QUESTIONS_PER_LESSON,
            "options_per_question": OPTIONS_PER_QUESTION,
        }

        user_prompt = f"""
Generate exactly {len(scenario_numbers)} different lessons.

The requested scenario numbers are:
{scenario_numbers}

Respect each scenario number exactly.

Topic and curriculum context:

{json.dumps(user_payload, ensure_ascii=False, indent=2)}

Additional requirements:

1. Generate exactly one lesson for each requested number.
2. All lessons must belong to the same topic and difficulty.
3. Avoid repeating scenarios or question concepts.
4. Ensure the answer is objectively defensible.
5. Randomize the position of correct answers.
"""

        for attempt in range(self.settings.openai_retries + 1):
            try:
                response = self.client.responses.parse(
                    model=self.settings.openai_model,
                    reasoning={
                        "effort": self.settings.reasoning_effort,
                    },
                    input=[
                        {
                            "role": "system",
                            "content": self.SYSTEM_PROMPT,
                        },
                        {
                            "role": "user",
                            "content": user_prompt,
                        },
                    ],
                    text_format=GeneratedLessonBatch,
                )

                parsed = response.output_parsed

                if parsed is None:
                    raise LessonGenerationError(
                        f"Model returned no structured output. "
                        f"Response ID: {response.id}"
                    )

                actual_numbers = [
                    lesson.scenario_number
                    for lesson in parsed.lessons
                ]

                if len(actual_numbers) != len(set(actual_numbers)):
                    raise LessonGenerationError(
                        "Duplicate scenario numbers in AI response"
                    )

                if set(actual_numbers) != set(scenario_numbers):
                    raise LessonGenerationError(
                        "AI response does not contain exactly "
                        "the requested scenario numbers"
                    )

                return GenerationResult(
                    lessons=parsed.lessons,
                    response_id=response.id,
                    model_name=self.settings.openai_model,
                    reasoning_effort=self.settings.reasoning_effort,
                )

            except (APIConnectionError, APIStatusError) as exc:
                retryable = (
                    isinstance(exc, APIConnectionError)
                    or exc.status_code in {
                        408, 409, 429,
                    }
                    or exc.status_code >= 500
                )

                if not retryable:
                    raise

                if attempt >= self.settings.openai_retries:
                    raise LessonGenerationError(
                        f"OpenAI request failed after "
                        f"{attempt + 1} attempts: {exc}"
                    ) from exc

                delay = min(2 ** attempt, 20)

                logger.warning(
                    "OpenAI request failed. Retry %s in %ss: %s",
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

        topics = catalog.get("topics")

        if not isinstance(topics, list) or not topics:
            raise ValueError(
                "Catalog must contain a non-empty topics array"
            )

        topic_ids = []

        for topic in topics:
            if not isinstance(topic, dict):
                raise ValueError("Invalid topic entry")

            if not isinstance(topic.get("id"), str) or not re.fullmatch(
                r"[a-z0-9_-]+",
                topic["id"],
            ):
                raise ValueError("Topic ID is required")

            topic_ids.append(str(topic["id"]))

            if "impacts" not in topic:
                raise ValueError(
                    f"Missing impacts for topic {topic['id']}"
                )

        if len(topic_ids) != len(set(topic_ids)):
            raise ValueError("Duplicate topic IDs in catalog")

        return catalog


# ============================================================
# CONTENT VALIDATION
# ============================================================

class LessonValidator:

    @staticmethod
    def validate(
        lesson: GeneratedLesson,
        scenario_number: int,
    ) -> None:

        if lesson.scenario_number != scenario_number:
            raise ValueError(
                f"Unexpected scenario number: "
                f"{lesson.scenario_number}"
            )

        if len(lesson.questions) != QUESTIONS_PER_LESSON:
            raise ValueError("Invalid question count")

        for question in lesson.questions:

            if len(question.options) != OPTIONS_PER_QUESTION:
                raise ValueError("Invalid option count")

            correct_count = sum(
                option.is_correct
                for option in question.options
            )

            if correct_count != 1:
                raise ValueError(
                    "A question must have exactly one correct answer"
                )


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
        topic: dict[str, Any],
        language_code: str,
        difficulty: str,
        sort_order: int,
        model_name: str,
        response_id: str,
        publish: bool,
    ) -> Lesson:

        topic_id = str(topic["id"])

        key = (
            f"{topic_id}-{difficulty}-"
            f"{draft.scenario_number:03d}"
        )

        if len(key) > 80:
            raise ValueError(
                f"Lesson key exceeds 80 characters: {key}"
            )

        subject = topic[language_code]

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
            "topic_id": topic_id,
            "scenario_number": draft.scenario_number,
            "generator": {
                "provider": "openai",
                "model": model_name,
                "response_id": response_id,
                "prompt_version": PROMPT_VERSION,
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
                topic["impacts"]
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
    - --force only updates existing AI drafts.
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
                        and existing.status == "draft"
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
        scenarios_per_topic: int = SCENARIOS_PER_TOPIC,
        batch_size: int = LESSONS_PER_REQUEST,
        publish: bool = False,
        force: bool = False,
        dry_run: bool = False,
        max_batches: int | None = None,
        refresh_cache: bool = False,
        workers: int = DEFAULT_WORKERS,
    ) -> SeedSummary:
        if scenarios_per_topic < 1:
            raise ValueError("Scenario count must be positive")
        if not 1 <= batch_size <= 10:
            raise ValueError("Batch size must be between 1 and 10")
        if not languages or len(languages) != len(set(languages)):
            raise ValueError("Languages must be non-empty and unique")
        if max_batches is not None and max_batches < 1:
            raise ValueError("Maximum batches must be positive")
        if not 1 <= workers <= MAX_WORKERS:
            raise ValueError(f"Workers must be between 1 and {MAX_WORKERS}")

        topics = catalog["topics"]
        topic_ids = [topic["id"] for topic in topics]
        if not topics or len(topic_ids) != len(set(topic_ids)):
            raise ValueError("Catalog topics must be non-empty and unique")
        for language in languages:
            for topic in topics:
                if not topic.get(language):
                    raise ValueError(f"Missing translation: {topic['id']} / {language}")

        topic_count = len(topics)
        total_batches = (
            len(languages)
            * len(DIFFICULTIES)
            * topic_count
            * math.ceil(scenarios_per_topic / batch_size)
        )
        summary = SeedSummary(total_batches=total_batches)
        catalog_hash = hashlib.sha256(
            json.dumps(
                catalog,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        batches = (
            LessonBatch(
                topic=topic,
                topic_index=topic_index,
                language_code=language,
                difficulty=difficulty,
                difficulty_index=difficulty_index,
                scenario_numbers=list(range(start, min(start + batch_size, scenarios_per_topic + 1))),
            )
            for language in languages
            for difficulty_index, difficulty in enumerate(DIFFICULTIES)
            for topic_index, topic in enumerate(topics)
            for start in range(1, scenarios_per_topic + 1, batch_size)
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
                    self._prepare_batch, batch, catalog_hash, scenarios_per_topic,
                    topic_count, publish, refresh_cache,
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
                            "Batch completed: topic=%s language=%s difficulty=%s "
                            "scenarios=%s (%d/%d batches)",
                            batch.topic["id"], batch.language_code, batch.difficulty,
                            batch.scenario_numbers, summary.batches, total_batches,
                        )
                    except Exception as error:
                        logger.exception(
                            "Batch failed: topic=%s language=%s difficulty=%s scenarios=%s",
                            batch.topic["id"], batch.language_code, batch.difficulty,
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
        scenarios_per_topic: int,
        topic_count: int,
        publish: bool,
        refresh_cache: bool,
    ) -> list[Lesson]:
        """Load or generate, validate and cache a single batch."""
        cache_args = {
            "language_code": batch.language_code,
            "difficulty": batch.difficulty,
            "topic_id": batch.topic["id"],
            "scenario_numbers": batch.scenario_numbers,
            "catalog_hash": catalog_hash,
        }
        generation = self.cache.load(
            **cache_args,
            model_name=self.model_name,
            reasoning_effort=self.reasoning_effort,
            refresh=refresh_cache,
        )
        cached = generation is not None
        if generation is None:
            logger.info(
                "Requesting topic=%s language=%s difficulty=%s scenarios=%s",
                batch.topic["id"], batch.language_code, batch.difficulty, batch.scenario_numbers,
            )
            generation = self.generator.generate_batch(
                topic=batch.topic,
                language_code=batch.language_code,
                difficulty=batch.difficulty,
                scenario_numbers=batch.scenario_numbers,
            )

        drafts = {draft.scenario_number: draft for draft in generation.lessons}
        if len(drafts) != len(generation.lessons) or set(drafts) != set(batch.scenario_numbers):
            raise LessonGenerationError("Unexpected generated scenario numbers")
        if generation.model_name != self.model_name:
            raise LessonGenerationError("Generated batch model does not match cache model")

        records = []
        for scenario_number in batch.scenario_numbers:
            draft = drafts[scenario_number]
            self.validator.validate(draft, scenario_number)
            sort_order = (
                batch.difficulty_index * scenarios_per_topic * topic_count
                + (scenario_number - 1) * topic_count
                + batch.topic_index
            )
            records.append(self.mapper.to_entity(
                draft=draft,
                topic=batch.topic,
                language_code=batch.language_code,
                difficulty=batch.difficulty,
                sort_order=sort_order,
                model_name=generation.model_name,
                response_id=generation.response_id,
                publish=publish,
            ))
        if not cached:
            self.cache.save(generation, **cache_args)
        return records


# ============================================================
# CLI
# ============================================================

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
        "--scenarios",
        type=int,
        default=SCENARIOS_PER_TOPIC,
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
        help="Replace existing AI-generated drafts only",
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
        help="Regenerate cached batches (incurs new OpenAI requests)",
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

    args = build_argument_parser().parse_args()
    if os.getenv("EUDAPOLIS_SEED_WRAPPER") != "1":
        raise SystemExit("Run lesson seeding with ./seed_data.sh.")

    settings = Settings.from_env()

    logger.info(
        "Starting Eudapolis lesson generator using %s",
        settings.openai_model,
    )

    catalog = CatalogLoader(args.catalog).load()

    engine = create_engine(settings.database_url, pool_pre_ping=True)
    session_factory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
        class_=Session,
    )
    seeder = LessonSeeder(
        generator=OpenAILessonGenerator(settings),
        repository=LessonRepository(session_factory),
        mapper=LessonMapper(),
        cache=LessonGenerationCache(LESSON_CACHE_DIR),
        model_name=settings.openai_model,
        reasoning_effort=settings.reasoning_effort,
    )

    try:
        if not args.dry_run:
            Base.metadata.create_all(engine)
            with session_factory() as session:
                seed_database(session)
                from backend.utils.accounts import seed_dev_account

                seed_dev_account(session, engine.url)

        summary = seeder.run(
            catalog=catalog,
            languages=args.languages,
            scenarios_per_topic=args.scenarios,
            batch_size=args.batch_size,
            publish=args.publish,
            force=args.force,
            dry_run=args.dry_run,
            max_batches=args.max_batches,
            refresh_cache=args.refresh_cache,
            workers=args.workers,
        )
        if args.dry_run:
            logger.info("Cache-only run finished; PostgreSQL was not modified.")
        _log_summary(summary)

    finally:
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
