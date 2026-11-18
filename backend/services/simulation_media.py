"""Create and persist AI illustrations for completed simulation runs."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import math
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.models.simulation_run import SimulationRun
from backend.services.lesson_media import LessonMediaService
from backend.utils.logging_utils import get_logger
from backend.utils.media_generation import (
    GeneratedImage,
    ImageGenerationError,
    LessonImageGenerator,
)


PROMPT_DIRECTORY = (
    Path(__file__).resolve().parents[1] / "templates" / "simulation"
)
PROMPT_TEMPLATE = "simulation_result_image.j2"
MEDIA_RESULT_KEY = "simulation_media"
MAX_TIMELINE_EVENTS = 5

logger = get_logger("backend.services.simulation_media")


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
    ) -> None:
        """Create a simulation media workflow with injectable collaborators."""
        self.generator = generator
        self.media_service = media_service or LessonMediaService()

    def existing_media(
        self,
        run: SimulationRun,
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
        return media

    def build_prompt(self, run: SimulationRun) -> str:
        """Render a bounded image prompt from validated simulation output."""
        context = self.build_context(run)
        try:
            environment = Environment(
                loader=FileSystemLoader(str(PROMPT_DIRECTORY)),
                undefined=StrictUndefined,
                autoescape=False,
                trim_blocks=True,
                lstrip_blocks=True,
            )
            return environment.get_template(PROMPT_TEMPLATE).render(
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

    def generate(self, run: SimulationRun) -> tuple[str, GeneratedImage]:
        """Generate one image and return its prompt and binary result."""
        prompt = self.build_prompt(run)
        self.generator = self.generator or LessonImageGenerator()
        return prompt, self.generator.generate_prompt(prompt)

    def persist(
        self,
        db: Session,
        run: SimulationRun,
        prompt: str,
        generated: GeneratedImage,
    ) -> dict[str, Any]:
        """Save generated bytes and atomically attach metadata to the run."""
        media_url = self.media_service.save_simulation_generated_bytes(
            generated.content,
            run.id,
            generated.media_type,
        )
        result = dict(run.result)
        media = {
            "url": media_url,
            "prompt": prompt,
            "model": getattr(
                getattr(self.generator, "settings", None),
                "model",
                None,
            ),
            "media_type": generated.media_type,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
        result[MEDIA_RESULT_KEY] = media
        run.result = result
        try:
            db.commit()
        except SQLAlchemyError:
            db.rollback()
            self.media_service.delete_local_asset(media_url)
            logger.exception(
                "Unable to persist generated simulation image for run=%s",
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
