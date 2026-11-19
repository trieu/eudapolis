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


def test_image_prompt_is_rendered_from_versioned_template():
    prompt = media_generation.build_lesson_image_prompt("A lesson about transit.")

    assert "A lesson about transit." in prompt
    assert "ZERO Vietnamese text" in prompt
    assert "Never copy or transcribe words from the LESSON" in prompt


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


@pytest.mark.parametrize(
    "message",
    [
        lambda image: SimpleNamespace(
            images=[{"image_url": {"url": image}}], content=None
        ),
        lambda image: SimpleNamespace(images=None, content=[{
            "inline_data": {"mime_type": "image/png", "data": image.split(",", 1)[1]}
        }]),
        lambda image: {"images": [{"image_url": image}], "content": None},
    ],
)
def test_gemini_completion_image_shapes_are_extracted(monkeypatch, message):
    image_bytes = b"lesson-image"
    image_data_uri = f"data:image/png;base64,{base64.b64encode(image_bytes).decode()}"
    response = {"choices": [{"message": message(image_data_uri)}]}
    monkeypatch.setattr(media_generation.litellm, "completion", lambda **kwargs: response)
    settings = image_settings(
        provider="gemini",
        model="gemini/gemini-3.1-flash-lite-image",
        api_key="test-key",
    )

    result = media_generation.LessonImageGenerator(settings).generate("Lesson context")

    assert result.content == image_bytes
    assert result.media_type == "image/png"


def test_gemini_completion_missing_image_reports_response_shape(monkeypatch):
    monkeypatch.setattr(
        media_generation.litellm,
        "completion",
        lambda **kwargs: SimpleNamespace(
            choices=[SimpleNamespace(
                finish_reason="stop",
                message=SimpleNamespace(content="text-only response", images=None),
            )]
        ),
    )
    settings = image_settings(
        provider="gemini",
        model="gemini/gemini-3.1-flash-lite-image",
        api_key="test-key",
    )

    with pytest.raises(media_generation.ImageGenerationError, match="finish_reason='stop'"):
        media_generation.LessonImageGenerator(settings).generate("Lesson context")


def test_unexpected_provider_error_is_normalized(monkeypatch, caplog):
    import logging

    caplog.set_level(logging.ERROR, logger="backend")
    logged_errors = []
    monkeypatch.setattr(
        media_generation.logger,
        "exception",
        lambda message, *args: logged_errors.append(message % args),
    )

    def failing_completion(**kwargs):
        raise RuntimeError("provider internals")

    monkeypatch.setattr(media_generation.litellm, "completion", failing_completion)
    settings = image_settings(
        provider="gemini",
        model="gemini/gemini-3.1-flash-lite-image",
        api_key="test-key",
    )

    with pytest.raises(
        media_generation.ImageGenerationError,
        match="provider request could not be completed",
    ):
        media_generation.LessonImageGenerator(settings).generate("Lesson context")

    assert any(
        "Unexpected LiteLLM image generation error (RuntimeError): provider internals"
        in message
        for message in logged_errors
    )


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


def test_bare_gemini_model_resolves_provider_and_litellm_name(monkeypatch):
    monkeypatch.setattr(media_generation, "load_dotenv", lambda **kwargs: None)
    monkeypatch.setenv("IMAGE_GENERATION_MODEL", "gemini-3.1-flash-lite-image")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")

    settings = media_generation.ImageGenerationSettings.from_environment()
    generator = media_generation.LessonImageGenerator(settings)

    assert settings.provider == "gemini"
    assert settings.api_key == "test-gemini-key"
    assert generator._litellm_model() == "gemini/gemini-3.1-flash-lite-image"

