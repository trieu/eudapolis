"""Create and persist AI illustrations for completed simulation runs."""

from __future__ import annotations

import hashlib
from collections import Counter
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import datetime, timezone
import math
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateError
from redis.exceptions import LockError, RedisError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.models.simulation_run import SimulationRun
from backend.services.lesson_media import LessonMediaService
from backend.utils import redis_utils
from backend.utils.logging_utils import get_logger
from backend.utils.media_generation import (
    ImageGenerationError,
    LessonImageGenerator,
)


PROMPT_DIRECTORY = (
    Path(__file__).resolve().parents[1] / "templates" / "simulation"
)
PROMPT_TEMPLATE = "simulation_result_image.j2"
MEDIA_RESULT_KEY = "simulation_media"
MAX_TIMELINE_EVENTS = 5
SIMULATION_MEDIA_CACHE_PREFIX = "eudapolis:simulation-media:v1:"
SIMULATION_MEDIA_LOCK_PREFIX = "eudapolis:simulation-media-lock:v1:"
SIMULATION_MEDIA_CACHE_TTL_SECONDS = 30 * 24 * 60 * 60
SIMULATION_MEDIA_LOCK_SECONDS = 360
SIMULATION_MEDIA_LOCK_WAIT_SECONDS = 30

logger = get_logger("backend.services.simulation_media")


@dataclass(frozen=True, slots=True)
class SimulationMediaArtifact:
    """Generated or cached image metadata before run attachment."""

    prompt: str
    prompt_hash: str
    cache_key: str
    url: str
    media_type: str
    model: str | None
    cache_hit: bool


class SimulationMediaCache:
    """Resolve prompt hashes and coordinate generation through Redis."""

    @staticmethod
    def get(prompt_hash: str) -> dict[str, Any] | None:
        """Return cached image metadata indexed by the prompt hash."""
        value = redis_utils.get_json(
            f"{SIMULATION_MEDIA_CACHE_PREFIX}{prompt_hash}"
        )
        if not isinstance(value, dict):
            return None
        if (
            not isinstance(value.get("url"), str)
            or not isinstance(value.get("media_type"), str)
            or value.get("cache_key") != prompt_hash
        ):
            return None
        return value

    @staticmethod
    def set(
        prompt_hash: str,
        *,
        url: str,
        media_type: str,
        model: str | None,
    ) -> None:
        """Cache content-addressed image metadata in Redis."""
        redis_utils.set_json(
            f"{SIMULATION_MEDIA_CACHE_PREFIX}{prompt_hash}",
            {
                "url": url,
                "cache_key": prompt_hash,
                "media_type": media_type,
                "model": model,
            },
            SIMULATION_MEDIA_CACHE_TTL_SECONDS,
        )

    @staticmethod
    def lock(prompt_hash: str):
        """Return a Redis-backed lock, or no lock when Redis is unavailable."""
        client = redis_utils.redis_client
        if client is None:
            return nullcontext()
        return client.lock(
            f"{SIMULATION_MEDIA_LOCK_PREFIX}{prompt_hash}",
            timeout=SIMULATION_MEDIA_LOCK_SECONDS,
            blocking_timeout=SIMULATION_MEDIA_LOCK_WAIT_SECONDS,
        )


def simulation_context_to_narrative(context: dict[str, Any]) -> str:
    """Convert bounded simulation facts into concise visual storytelling prose.

    Args:
        context: Allowlisted output from ``SimulationMediaCreator.build_context``.

    Returns:
        Plain-language simulation context suitable for an image prompt.
    """
    final = context.get("final_checkpoint")
    summary = context.get("summary", context)
    if not isinstance(final, dict):
        final = {}

    paragraphs = [
        _describe_city_outcome(context, final),
        _describe_metric_change(context.get("initial_metrics"), final),
        _describe_city_layout(context.get("map"), context.get("placements")),
        _describe_resilience_impacts(context.get("resilience_impacts")),
        _describe_recent_events(context.get("recent_events")),
        _describe_infrastructure(
            context.get("essential_infrastructure"),
            final.get("infrastructure"),
        ),
        _describe_planning_suggestion(summary.get("planning_suggestion")),
    ]
    return "\n\n".join(paragraph for paragraph in paragraphs if paragraph)


def _describe_city_outcome(
    context: dict[str, Any],
    final: dict[str, Any],
) -> str:
    outcome = _humanize(context.get("outcome"))
    year = _format_number(final.get("yr"))
    score = _format_number(context.get("score"))
    population = _format_number(final.get("pop"))
    outcome_clause = f"The simulation ended with a {outcome} city"
    if year:
        outcome_clause += f" at year {year}"
    if score:
        outcome_clause += f" and a final score of {score} out of 100"
    if population:
        outcome_clause += f", serving about {population} residents"
    outcome_clause += "."

    final_scores = []
    for label, key in (
        ("wellbeing", "wb"),
        ("wealth", "we"),
        ("happiness", "ha"),
        ("resilience", "R"),
    ):
        value = _format_number(final.get(key))
        if value:
            final_scores.append(f"{label} {value}")
    if final_scores:
        outcome_clause += " Final indicators are " + ", ".join(
            final_scores
        ) + "."
    return outcome_clause


def _describe_metric_change(
    initial: Any,
    final: dict[str, Any],
) -> str:
    if not isinstance(initial, dict):
        return ""
    changes = []
    for label, initial_key, final_key in (
        ("wellbeing", "wb", "wb"),
        ("wealth", "we", "we"),
        ("happiness", "ha", "ha"),
    ):
        start = _finite_number(initial.get(initial_key))
        end = _finite_number(final.get(final_key))
        if start is None or end is None:
            continue
        difference = end - start
        direction = (
            "improved"
            if difference > 0
            else "declined"
            if difference < 0
            else "remained stable"
        )
        changes.append(
            f"{label} {direction}"
            + (
                f" by {_format_number(abs(difference))} points"
                if difference
                else ""
            )
        )
    if not changes:
        return ""
    return "Across the simulation, " + "; ".join(changes) + "."


def _describe_city_layout(map_context: Any, placements: Any) -> str:
    phrases = []
    setting = ""
    if isinstance(map_context, dict):
        name = map_context.get("name")
        if isinstance(name, str) and name.strip():
            setting = f"The setting is {name.strip()}"
        geography = map_context.get("geography")
        if isinstance(geography, dict):
            location = [
                value
                for key in ("region", "country_code", "country_name")
                if isinstance((value := geography.get(key)), str)
                and value.strip()
            ]
            if location:
                location_text = ", ".join(dict.fromkeys(location))
                setting = (
                    f"{setting} in {location_text}"
                    if setting
                    else f"The setting is in {location_text}"
                )
    if setting:
        phrases.append(setting)

    if isinstance(placements, list):
        counts = Counter(
            placement["type"]
            for placement in placements
            if isinstance(placement, dict)
            and isinstance(placement.get("type"), str)
        )
        if counts:
            assets = [
                f"{count} {_humanize(building_type)}"
                for building_type, count in counts.most_common()
            ]
            phrases.append(
                "The visible city layout includes " + ", ".join(assets)
            )
    if not phrases:
        return ""
    return ". ".join(phrases) + "."


def _describe_resilience_impacts(impacts: Any) -> str:
    if not isinstance(impacts, list) or not impacts:
        return ""
    descriptions = []
    for impact in impacts:
        if not isinstance(impact, dict):
            continue
        name = _humanize(impact.get("name") or impact.get("type"))
        year = _format_number(impact.get("year"))
        penalty = _format_number(impact.get("penalty"))
        description = name
        if year:
            description += f" in year {year}"
        if penalty:
            description += f" reduced resilience by {penalty}"
        descriptions.append(description)
    if not descriptions:
        return ""
    return (
        "The most important visible pressures were "
        + "; ".join(descriptions)
        + "."
    )


def _describe_recent_events(events: Any) -> str:
    if not isinstance(events, list) or not events:
        return ""
    descriptions = []
    for event in events:
        if not isinstance(event, dict):
            continue
        event_type = _humanize(event.get("type"))
        outcome = _humanize(event.get("outcome"))
        year = _format_number(event.get("year"))
        text = event_type
        if outcome and outcome != event_type:
            text += f" with {outcome}"
        if year:
            text += f" around year {year}"
        descriptions.append(text)
    if not descriptions:
        return ""
    return "Recent city events included " + "; ".join(descriptions) + "."


def _describe_infrastructure(essential: Any, final: Any) -> str:
    recommendations = []
    if isinstance(essential, dict):
        if essential.get("survival_services_sufficient") is True:
            recommendations.append(
                "essential survival services were sufficient"
            )
        raw_recommendations = essential.get("recommendations")
        if isinstance(raw_recommendations, list):
            recommendations.extend(
                _humanize(
                    recommendation.get("building_name")
                    or recommendation.get("building_id")
                )
                for recommendation in raw_recommendations
                if isinstance(recommendation, dict)
            )

    if isinstance(final, dict):
        sufficient = final.get("survival_services_sufficient")
        if sufficient is True and not recommendations:
            recommendations.append("essential survival services were sufficient")
        elif sufficient is False and not recommendations:
            recommendations.append("essential service capacity remained strained")

    if not recommendations:
        return ""
    missing = [
        item
        for item in recommendations
        if item != "essential survival services were sufficient"
        and item != "essential service capacity remained strained"
    ]
    if missing:
        return (
            "The planning scene should emphasize unmet infrastructure needs for "
            + ", ".join(missing[:5])
            + "."
        )
    return "The city infrastructure state shows that " + recommendations[0] + "."


def _describe_planning_suggestion(suggestion: Any) -> str:
    if not isinstance(suggestion, str) or not suggestion.strip():
        return ""
    return (
        "The clearest future planning opportunity is to strengthen "
        f"{_humanize(suggestion)}."
    )


def _humanize(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        return "the city"
    return value.replace("_", " ").replace("-", " ").strip()


def _finite_number(value: Any) -> float | None:
    if (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    ):
        return float(value)
    return None


def _format_number(value: Any) -> str:
    number = _finite_number(value)
    if number is None:
        return ""
    return f"{number:g}"


class SimulationMediaCreator:
    """Build prompts, generate images, and attach them to simulation runs."""

    def __init__(
        self,
        generator: LessonImageGenerator | None = None,
        media_service: LessonMediaService | None = None,
        language_code: str = "en",
    ) -> None:
        """Create a simulation media workflow with injectable collaborators."""
        self.generator = generator
        self.media_service = media_service or LessonMediaService()
        if language_code not in ("en", "vi"):
            raise ImageGenerationError("Unsupported simulation media language")
        self.language_code = language_code

    def existing_media(
        self,
        run: SimulationRun,
        language_code: str | None = None,
    ) -> dict[str, Any] | None:
        """Return validated persisted media metadata for a completed run."""
        result = run.result
        if not isinstance(result, dict):
            return None
        media = result.get(MEDIA_RESULT_KEY)
        if not isinstance(media, dict):
            return None
        if (
            not isinstance(media.get("url"), str)
            or not isinstance(media.get("prompt"), str)
        ):
            return None
        requested_language = language_code or self.language_code
        if requested_language is not None:
            language_text = "Vietnamese" if requested_language == "vi" else "English"
            if f"**Language Code:** {language_text}" not in media["prompt"]:
                return None
        return media

    def build_prompt(self, run: SimulationRun) -> str:
        """Render a bounded image prompt from validated simulation output."""
        context = self.build_context(run)
        try:
            language_text = "Vietnamese" if self.language_code == "vi" else "English"
            environment = Environment(
                loader=FileSystemLoader(str(PROMPT_DIRECTORY)),
                undefined=StrictUndefined,
                autoescape=False,
                trim_blocks=True,
                lstrip_blocks=True,
            )
            return environment.get_template(PROMPT_TEMPLATE).render(
                city_name=context.get("city_name") or "Eudapolis",
                language_text=language_text,
                simulation_context=simulation_context_to_narrative(context),
            ).strip()
        except TemplateError as error:
            raise ImageGenerationError(
                f"Unable to render simulation image prompt: {error}"
            ) from error

    def build_context(self, run: SimulationRun) -> dict[str, Any]:
        """Select stable result facts that are useful for visual generation."""
        result = run.result
        if not isinstance(result, dict):
            raise ImageGenerationError("Simulation result is invalid")
        summary = result.get("summary")
        timeline = result.get("timeline")
        initial_metrics = result.get("initial_metrics")
        if (
            not isinstance(summary, dict)
            or not isinstance(timeline, list)
            or not timeline
            or not isinstance(timeline[-1], dict)
            or not isinstance(initial_metrics, dict)
        ):
            raise ImageGenerationError(
                "Simulation result is incomplete for image generation"
            )

        final = timeline[-1]
        city_context = result.get("city_context")
        map_snapshot = (
            city_context.get("map")
            if isinstance(city_context, dict)
            else None
        )
        return {
            "simulation_run_id": run.id,
            "city_name": self._city_name(map_snapshot),
            "outcome": summary.get("outcome"),
            "score": summary.get("score"),
            "planning_suggestion": summary.get("planning_suggestion"),
            "initial_metrics": {
                key: initial_metrics.get(key)
                for key in ("wb", "we", "ha", "pop", "housing", "infrastructure")
                if key in initial_metrics
            },
            "final_checkpoint": {
                key: final.get(key)
                for key in (
                    "yr",
                    "wb",
                    "we",
                    "ha",
                    "R",
                    "pop",
                    "dead",
                    "housing",
                    "infrastructure",
                )
                if key in final
            },
            "resilience_impacts": self._resilience_impacts(summary),
            "essential_infrastructure": summary.get(
                "essential_infrastructure"
            ),
            "recent_events": self._recent_events(timeline),
            "map": self._map_context(map_snapshot),
            "placements": self._placements(run.city_input),
        }

    def generate(self, run: SimulationRun) -> SimulationMediaArtifact:
        """Reuse or generate one content-addressed image for a run."""
        prompt = self.build_prompt(run)
        prompt_hash = self.hash_prompt(prompt)
        cache_key = prompt_hash
        try:
            with SimulationMediaCache.lock(prompt_hash):
                return self._resolve_artifact(
                    prompt,
                    prompt_hash,
                    cache_key,
                )
        except (LockError, RedisError) as error:
            logger.warning(
                "Redis simulation image coordination failed for hash=%s: %s",
                prompt_hash,
                error,
            )
            cached = SimulationMediaCache.get(prompt_hash)
            if cached is not None:
                return self._artifact_from_cached(
                    prompt,
                    prompt_hash,
                    cached,
                )
            raise ImageGenerationError(
                "The simulation image cache is temporarily unavailable"
            ) from error

    def _resolve_artifact(
        self,
        prompt: str,
        prompt_hash: str,
        cache_key: str,
    ) -> SimulationMediaArtifact:
        cached = SimulationMediaCache.get(prompt_hash)
        if cached is not None:
            return self._artifact_from_cached(
                prompt,
                prompt_hash,
                cached,
            )

        cached = self.media_service.find_simulation_cached_asset(cache_key)
        if cached is not None:
            media_url, media_type = cached
            SimulationMediaCache.set(
                prompt_hash,
                url=media_url,
                media_type=media_type,
                model=None,
            )
            return SimulationMediaArtifact(
                prompt=prompt,
                prompt_hash=prompt_hash,
                cache_key=cache_key,
                url=media_url,
                media_type=media_type,
                model=None,
                cache_hit=True,
            )

        self.generator = self.generator or LessonImageGenerator()
        generated = self.generator.generate_prompt(prompt)
        media_url = self.media_service.save_simulation_cached_bytes(
            generated.content,
            cache_key,
            generated.media_type,
        )
        model = getattr(
            getattr(self.generator, "settings", None),
            "model",
            None,
        )
        SimulationMediaCache.set(
            prompt_hash,
            url=media_url,
            media_type=generated.media_type,
            model=model,
        )
        return SimulationMediaArtifact(
            prompt=prompt,
            prompt_hash=prompt_hash,
            cache_key=cache_key,
            url=media_url,
            media_type=generated.media_type,
            model=model,
            cache_hit=False,
        )

    @staticmethod
    def _artifact_from_cached(
        prompt: str,
        prompt_hash: str,
        cached: dict[str, Any],
    ) -> SimulationMediaArtifact:
        return SimulationMediaArtifact(
            prompt=prompt,
            prompt_hash=prompt_hash,
            cache_key=prompt_hash,
            url=cached["url"],
            media_type=cached["media_type"],
            model=(
                cached["model"]
                if isinstance(cached.get("model"), str)
                else None
            ),
            cache_hit=True,
        )

    @staticmethod
    def hash_prompt(prompt: str) -> str:
        """Return the stable cache hash for one rendered simulation prompt."""
        if not isinstance(prompt, str) or not prompt.strip():
            raise ImageGenerationError(
                "Simulation image prompt must not be empty"
            )
        return hashlib.sha256(prompt.encode("utf-8")).hexdigest()

    def persist(
        self,
        db: Session,
        run: SimulationRun,
        artifact: SimulationMediaArtifact,
    ) -> dict[str, Any]:
        """Save generated bytes and atomically attach metadata to the run."""
        result = dict(run.result)
        media = {
            "url": artifact.url,
            "prompt": artifact.prompt,
            "prompt_hash": artifact.prompt_hash,
            "cache_key": artifact.cache_key,
            "cache_hit": artifact.cache_hit,
            "model": artifact.model,
            "media_type": artifact.media_type,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
        result[MEDIA_RESULT_KEY] = media
        run.result = result
        try:
            db.commit()
        except SQLAlchemyError:
            db.rollback()
            logger.exception(
                "Unable to attach cached simulation image for run=%s",
                run.id,
            )
            raise
        return media

    @staticmethod
    def _resilience_impacts(summary: dict[str, Any]) -> list[dict[str, Any]]:
        impacts = summary.get("resilience_impacts")
        if not isinstance(impacts, list):
            return []
        return [
            {
                key: impact.get(key)
                for key in ("type", "name", "year", "penalty")
                if key in impact
            }
            for impact in impacts[-MAX_TIMELINE_EVENTS:]
            if isinstance(impact, dict)
        ]

    @staticmethod
    def _recent_events(
        timeline: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        events = []
        for checkpoint in reversed(timeline):
            if len(events) >= MAX_TIMELINE_EVENTS:
                break
            checkpoint_events = checkpoint.get("events")
            if not isinstance(checkpoint_events, list):
                continue
            for occurrence in reversed(checkpoint_events):
                if len(events) >= MAX_TIMELINE_EVENTS:
                    break
                if not isinstance(occurrence, dict):
                    continue
                events.append({
                    "type": occurrence.get("type"),
                    "outcome": occurrence.get("outcome"),
                    "year": occurrence.get(
                        "event_year",
                        checkpoint.get("yr"),
                    ),
                })
        return list(reversed(events))

    @staticmethod
    def _map_context(map_snapshot: Any) -> dict[str, Any] | None:
        if not isinstance(map_snapshot, dict):
            return None
        return {
            key: map_snapshot.get(key)
            for key in ("name", "geography")
            if key in map_snapshot
        }

    @staticmethod
    def _city_name(map_snapshot: Any) -> str:
        if not isinstance(map_snapshot, dict):
            return "Eudapolis"
        name = map_snapshot.get("name")
        if not isinstance(name, str) or not name.strip():
            return "Eudapolis"
        return name.strip()

    @staticmethod
    def _placements(city_input: Any) -> list[dict[str, Any]]:
        if not isinstance(city_input, dict):
            return []
        placements = city_input.get("placements")
        if not isinstance(placements, list):
            return []
        return [
            {
                key: placement.get(key)
                for key in ("type", "x", "y")
                if key in placement
            }
            for placement in placements
            if isinstance(placement, dict)
        ]
