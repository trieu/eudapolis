import base64
from types import SimpleNamespace

import pytest

from backend.utils import media_generation


def image_settings(**overrides):
    values = {
        "provider": "openai",
        "model": "openai/gpt-image-1",
        "api_key": "test-key",
        "size": "1536x1024",
        "aspect_ratio": "16:9",
        "quality": "low",
        "timeout": 1,
    }
    return media_generation.ImageGenerationSettings(**{**values, **overrides})


def test_build_lesson_image_context_uses_lesson_content_without_questions():
    content = media_generation.build_lesson_image_context(
        "Transit planning",
        {
            "summary": "Plan a connected neighborhood.",
            "questions": [{"prompt": "Which route serves residents best?"}],
        },
    )

    assert "Transit planning" in content
    assert "Plan a connected neighborhood." in content
    assert "Which route serves residents best?" not in content


def test_lesson_image_generator_decodes_litellm_image(monkeypatch):
    image = b"\x89PNG\r\n\x1a\nimage"
    requests = []

    def image_generation(**kwargs):
        requests.append(kwargs)
        return SimpleNamespace(data=[SimpleNamespace(
            b64_json=base64.b64encode(image).decode(),
            url=None,
        )])

    monkeypatch.setattr(media_generation.litellm, "image_generation", image_generation)
    generated = media_generation.LessonImageGenerator(image_settings()).generate(
        "A lesson about transit."
    )

    assert generated.content == image
    assert generated.media_type == "image/png"
    assert "response_format" not in requests[0]
    assert "A lesson about transit." in requests[0]["prompt"]
    assert "Which route is most accessible?" not in requests[0]["prompt"]


@pytest.mark.parametrize("model", ["", "openai/gpt-image-1"])
def test_image_generation_settings_require_model_and_openai_key(monkeypatch, model):
    monkeypatch.setattr(media_generation, "load_dotenv", lambda **kwargs: None)
    monkeypatch.setenv("IMAGE_GENERATION_MODEL", model)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPEN_AI_KEY", raising=False)

    with pytest.raises(media_generation.ImageGenerationError):
        media_generation.ImageGenerationSettings.from_environment()


def test_non_openai_generation_does_not_forward_openai_key(monkeypatch):
    monkeypatch.setattr(media_generation, "load_dotenv", lambda **kwargs: None)
    monkeypatch.setenv("IMAGE_GENERATION_MODEL", "custom/image-model")
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated-key")

    settings = media_generation.ImageGenerationSettings.from_environment()

    assert settings.api_key is None

