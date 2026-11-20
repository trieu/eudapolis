"""Verify result-based simulation image creation and persistence."""

from types import SimpleNamespace
import json

from backend.models.simulation_run import SimulationRun
from backend.services.lesson_media import LessonMediaService
from backend.services.simulation_media import (
    SimulationMediaCreator,
    simulation_context_to_narrative,
)
from backend.utils.media_generation import GeneratedImage
from backend.utils import redis_utils


def _simulation_run() -> SimulationRun:
    return SimulationRun(
        id="simulation-run-1",
        profile_id="profile-1",
        city_map_id=None,
        rule_id=1,
        rule_version=1,
        city_input={
            "placements": [
                {"type": "home", "x": 1, "y": 2},
                {"type": "clinic", "x": 4, "y": 2},
            ]
        },
        result={
            "initial_metrics": {
                "wb": 65,
                "we": 70,
                "ha": 68,
                "pop": 100,
            },
            "timeline": [
                {
                    "yr": 100,
                    "wb": 72,
                    "we": 68,
                    "ha": 74,
                    "R": 45,
                    "pop": 180,
                    "dead": 0,
                    "events": [
                        {
                            "type": "weather",
                            "outcome": "protective_infrastructure_reduced_impact",
                            "event_year": 95,
                        }
                    ],
                }
            ],
            "summary": {
                "score": 68,
                "outcome": "fragile",
                "planning_suggestion": "resilience",
                "resilience_impacts": [
                    {
                        "type": "weather",
                        "name": "heatwave",
                        "year": 95,
                        "penalty": 5,
                    }
                ],
                "essential_infrastructure": None,
            },
            "city_context": {
                "map": {
                    "name": "Test City",
                    "geography": {"country_code": "VN"},
                }
            },
        },
    )


def test_simulation_media_creator_builds_result_based_prompt():
    creator = SimulationMediaCreator()

    prompt = creator.build_prompt(_simulation_run())

    assert "**City:** Test City" in prompt
    assert "**Language Code:** English" in prompt
    assert "The simulation ended with a fragile city at year 100" in prompt
    assert "strengthen resilience" in prompt
    assert "1 home" in prompt
    assert "heatwave in year 95 reduced resilience by 5" in prompt
    assert "{" not in prompt


def test_simulation_media_creator_builds_vietnamese_prompt():
    creator = SimulationMediaCreator(language_code="vi")

    prompt = creator.build_prompt(_simulation_run())

    assert "**Language Code:** Vietnamese" in prompt
    assert "one small, compact simulation-summary label" in prompt
    assert "Do not display wellbeing, wealth, happiness, resilience" in prompt
    assert "Điểm số: [score]/100" in prompt
    assert 'Never render the words "Vietnamese", "English"' in prompt


def test_simulation_context_to_narrative_uses_meaningful_sentences():
    creator = SimulationMediaCreator()
    context = creator.build_context(_simulation_run())

    narrative = simulation_context_to_narrative(context)

    assert "wellbeing improved by 7 points" in narrative
    assert "wealth declined by 2 points" in narrative
    assert "The visible city layout includes 1 home, 1 clinic" in narrative
    assert "Recent city events included weather" in narrative
    assert "{" not in narrative
    assert "[" not in narrative


def test_simulation_media_creator_generates_and_persists_run_media(
    tmp_path,
    monkeypatch,
):
    generated = GeneratedImage(
        content=b"\x89PNG\r\n\x1a\nsimulation-image",
        media_type="image/png",
    )

    class FakeGenerator:
        settings = SimpleNamespace(model="test/image-model")
        calls = 0

        def generate_prompt(self, prompt):
            self.calls += 1
            assert "**City:** Test City" in prompt
            return generated

    class FakeRedisLock:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    class FakeRedis:
        def __init__(self):
            self.values = {}

        def lock(self, *_args, **_kwargs):
            return FakeRedisLock()

        def get(self, key):
            return self.values.get(key)

        def setex(self, key, _ttl, value):
            self.values[key] = value

    fake_redis = FakeRedis()
    monkeypatch.setattr(redis_utils, "redis_client", fake_redis)

    class FakeDatabase:
        def __init__(self):
            self.committed = False

        def commit(self):
            self.committed = True

        def rollback(self):
            self.committed = False

    run = _simulation_run()
    media_service = LessonMediaService(tmp_path)
    database = FakeDatabase()
    generator = FakeGenerator()
    creator = SimulationMediaCreator(generator, media_service)

    artifact = creator.generate(run)
    media = creator.persist(database, run, artifact)

    assert artifact.url == (
        f"/media-assets/simulated-assets/"
        f"simulation_{artifact.cache_key}.png"
    )
    assert media["model"] == "test/image-model"
    assert media["cache_key"] == creator.hash_prompt(artifact.prompt)
    assert media["cache_hit"] is False
    assert run.result["simulation_media"] == media
    assert database.committed
    assert generator.calls == 1

    repeated_run = _simulation_run()
    repeated_run.id = "simulation-run-2"
    repeated = creator.generate(repeated_run)

    assert repeated.url == artifact.url
    assert repeated.cache_hit is True
    assert repeated.model == "test/image-model"
    assert generator.calls == 1
    assert len(fake_redis.values) == 1
    cached = json.loads(next(iter(fake_redis.values.values())))
    assert cached["cache_key"] == artifact.cache_key
    assert cached["url"] == artifact.url


def test_lesson_media_service_saves_simulation_image_in_simulated_assets(tmp_path):
    service = LessonMediaService(tmp_path)

    media_url = service.save_simulation_generated_bytes(
        b"\x89PNG\r\n\x1a\nsimulation-image",
        "run-123",
        "image/png",
    )

    assert media_url == (
        "/media-assets/simulated-assets/simulation_run-123.png"
    )
    assert (
        tmp_path
        / "simulated-assets"
        / "simulation_run-123.png"
    ).read_bytes().endswith(b"simulation-image")
