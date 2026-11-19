"""Generate lesson illustrations through LiteLLM (Google AI Studio, Vertex AI, and OpenAI)."""

from __future__ import annotations

import base64
import binascii
import json
import math
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import httpx
import litellm
from dotenv import load_dotenv
from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateError
from litellm.exceptions import APIError
from litellm.types.utils import ImageResponse

from backend.utils.logging_utils import get_logger

# Default to Google AI Studio's Gemini 3.1 Flash-Lite Image (Nano Banana 2 Lite)
DEFAULT_IMAGE_MODEL = "gemini-3.1-flash-lite-image"
DEFAULT_IMAGE_SIZE = "1024x1024"
DEFAULT_IMAGE_ASPECT_RATIO = "16:9"
DEFAULT_IMAGE_QUALITY = "low"
DEFAULT_TIMEOUT_SECONDS = 300.0
LESSON_IMAGE_PROMPT_DIRECTORY = Path(__file__).resolve().parents[1] / "templates" / "lesson_generation"
LESSON_IMAGE_PROMPT_TEMPLATE = "lesson_image.j2"

GOOGLE_AI_PROVIDERS = frozenset({"gemini", "google"})
GOOGLE_ALL_PROVIDERS = frozenset({"gemini", "google", "vertex_ai"})

# Discrete aspect ratios supported by Gemini 3.1 Flash-Lite Image
SUPPORTED_GEMINI_ASPECT_RATIOS = frozenset(
    {
        "1:1",
        "1:4",
        "4:1",
        "1:8",
        "8:1",
        "2:3",
        "3:2",
        "3:4",
        "4:3",
        "4:5",
        "5:4",
        "9:16",
        "16:9",
        "21:9",
    }
)

logger = get_logger("backend.utils.media_generation")

# Drop unsupported provider-specific parameters automatically when switching providers
litellm.drop_params = True


class ImageGenerationError(RuntimeError):
    """Raised when an image provider cannot produce a usable image."""


@dataclass(frozen=True)
class GeneratedImage:
    """Binary image payload and MIME type returned by a provider."""

    content: bytes
    media_type: str

    def __post_init__(self) -> None:
        if not self.content:
            raise ImageGenerationError("Generated image content is empty")


@dataclass(frozen=True)
class ImageGenerationSettings:
    """Validated configuration for a LiteLLM image-generation request."""

    provider: str
    model: str
    api_key: str | None
    size: str
    aspect_ratio: str
    quality: str
    timeout: float
    debug: bool = False

    @classmethod
    def from_environment(cls) -> ImageGenerationSettings:
        """Load and validate provider settings from environment variables."""
        load_dotenv(override=True)

        model = os.getenv("IMAGE_GENERATION_MODEL", DEFAULT_IMAGE_MODEL).strip()
        if not model:
            raise ImageGenerationError("IMAGE_GENERATION_MODEL must not be empty")

        provider = cls._extract_provider(model)
        api_key = cls._resolve_api_key(provider)
        aspect_ratio = (
            os.getenv("IMAGE_GENERATION_ASPECT_RATIO", "").strip()
            or DEFAULT_IMAGE_ASPECT_RATIO
        )
        if provider in GOOGLE_ALL_PROVIDERS and aspect_ratio not in SUPPORTED_GEMINI_ASPECT_RATIOS:
            raise ImageGenerationError(
                f"Unsupported aspect ratio '{aspect_ratio}' for {model}. "
                f"Supported values: {', '.join(sorted(SUPPORTED_GEMINI_ASPECT_RATIOS))}"
            )

        timeout = cls._parse_positive_float(
            os.getenv("IMAGE_GENERATION_TIMEOUT", str(DEFAULT_TIMEOUT_SECONDS)),
            name="IMAGE_GENERATION_TIMEOUT",
        )
        debug = os.getenv("IMAGE_GENERATION_DEBUG", "false").strip().lower() in {
            "1",
            "true",
            "yes",
        }

        return cls(
            provider=provider,
            model=model,
            api_key=api_key,
            size=os.getenv("IMAGE_GENERATION_SIZE", "").strip() or DEFAULT_IMAGE_SIZE,
            aspect_ratio=aspect_ratio,
            quality=os.getenv("IMAGE_GENERATION_QUALITY", "").strip() or DEFAULT_IMAGE_QUALITY,
            timeout=timeout,
            debug=debug,
        )

    @staticmethod
    def _extract_provider(model: str) -> str:
        """Return normalized LiteLLM provider prefix (defaults to 'openai')."""
        if "/" in model:
            return model.split("/", 1)[0].strip().lower()
        if model.lower().startswith("gemini-"):
            return "gemini"
        return "openai"

    @staticmethod
    def _resolve_api_key(provider: str) -> str | None:
        """Resolve and validate credentials required for the target provider."""
        if provider == "openai":
            api_key = os.getenv("OPENAI_API_KEY") or os.getenv("OPEN_AI_KEY")
            if not api_key:
                raise ImageGenerationError(
                    "OPENAI_API_KEY (or legacy OPEN_AI_KEY) is not configured"
                )
            return api_key.strip()

        if provider in GOOGLE_AI_PROVIDERS:
            api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
            if not api_key:
                raise ImageGenerationError(
                    "GEMINI_API_KEY (or GOOGLE_API_KEY) is not configured for Google AI Studio"
                )
            return api_key.strip()

        if provider == "vertex_ai":
            if not (os.getenv("VERTEXAI_PROJECT") or os.getenv("GOOGLE_CLOUD_PROJECT")):
                raise ImageGenerationError(
                    "VERTEXAI_PROJECT (or GOOGLE_CLOUD_PROJECT) must be set for Vertex AI"
                )
            return None  # Vertex AI authenticates via Application Default Credentials (ADC)

        return None

    @staticmethod
    def _parse_positive_float(raw_value: str, *, name: str) -> float:
        """Parse and validate a strictly positive float environment value."""
        try:
            parsed = float(raw_value)
        except ValueError as error:
            raise ImageGenerationError(f"{name} must be a positive number") from error

        if parsed <= 0:
            raise ImageGenerationError(f"{name} must be positive")
        return parsed


def build_lesson_image_context(title: str, content: Mapping[str, object]) -> str:
    """Serialize non-empty lesson fields into clean JSON context for prompt building."""
    raw_fields = {
        "title": title.strip(),
        "summary": content.get("summary"),
        "facts": content.get("facts"),
        "learning_objectives": content.get("learning_objectives"),
        "scenario": content.get("scenario"),
    }
    filtered_content = {
        key: value for key, value in raw_fields.items() if value not in (None, "", [], {})
    }
    return json.dumps(filtered_content, ensure_ascii=False, default=str)


def build_lesson_image_prompt(lesson_content: str) -> str:
    """Render the image prompt from the version-controlled Jinja template."""
    try:
        environment = Environment(
            loader=FileSystemLoader(str(LESSON_IMAGE_PROMPT_DIRECTORY)),
            undefined=StrictUndefined,
            autoescape=False,
            trim_blocks=True,
            lstrip_blocks=True,
        )
        return environment.get_template(LESSON_IMAGE_PROMPT_TEMPLATE).render(
            lesson_content=lesson_content,
        ).strip()
    except TemplateError as error:
        raise ImageGenerationError(
            f"Unable to render lesson image prompt: {error}"
        ) from error


class LessonImageGenerator:
    """Generate lesson illustrations through LiteLLM across supported providers."""

    def __init__(self, settings: ImageGenerationSettings | None = None) -> None:
        self.settings = settings or ImageGenerationSettings.from_environment()
        if self.settings.debug:
            litellm.turn_on_debug()  # type: ignore[no-untyped-call]

    def generate(self, lesson_content: str) -> GeneratedImage:
        """Generate a single lesson illustration from serialized lesson content."""
        prompt = build_lesson_image_prompt(lesson_content)
        return self.generate_prompt(prompt)

    def generate_prompt(self, prompt: str) -> GeneratedImage:
        """Generate a single illustration from a fully rendered prompt."""
        try:
            if self._uses_gemini_generate_content():
                return self._generate_via_completion(prompt)
            return self._generate_via_image_endpoint(prompt)
        except APIError as error:
            logger.exception(
                "LiteLLM image provider API error (%s): %s",
                type(error).__name__,
                error,
            )
            raise ImageGenerationError(f"The image provider request failed: {error}") from error
        except ImageGenerationError:
            raise
        except Exception as error:
            logger.exception(
                "Unexpected LiteLLM image generation error (%s): %s",
                type(error).__name__,
                error,
            )
            raise ImageGenerationError(
                "The image provider request could not be completed"
            ) from error

    def _uses_gemini_generate_content(self) -> bool:
        """Return True for Gemini native multimodal image models (e.g. gemini-3.1-flash-lite-image)."""
        model_id = self.settings.model.split("/", 1)[-1].lower()
        return "gemini-" in model_id and "image" in model_id

    def _litellm_model(self) -> str:
        """Add LiteLLM's provider prefix when a bare Gemini model is configured."""
        if "/" not in self.settings.model and self.settings.provider in GOOGLE_AI_PROVIDERS:
            return f"gemini/{self.settings.model}"
        return self.settings.model

    def _generate_via_completion(self, prompt: str) -> GeneratedImage:
        """Generate an image via Gemini's native generateContent endpoint through LiteLLM."""
        # Gemini 3.1 Flash-Lite Image supports 1K (1024px) output only; 2K/4K are unsupported
        image_config: dict[str, str] = {"aspectRatio": self.settings.aspect_ratio}
        if "flash-lite-image" in self.settings.model.lower():
            image_config["imageSize"] = "1K"

        request_kwargs: dict[str, Any] = {
            "model": self._litellm_model(),
            "messages": [{"role": "user", "content": prompt}],
            "modalities": ["image", "text"],
            "timeout": math.ceil(self.settings.timeout),
            "extra_body": {
                "generationConfig": {
                    "imageConfig": image_config,
                }
            },
        }
        if self.settings.api_key:
            request_kwargs["api_key"] = self.settings.api_key

        response = litellm.completion(**request_kwargs)
        image_ref = self._extract_completion_image_url(response)
        return self._resolve_image_reference(image_ref)

    def _generate_via_image_endpoint(self, prompt: str) -> GeneratedImage:
        """Generate an image via LiteLLM's image_generation endpoint (Imagen / OpenAI)."""
        request_kwargs: dict[str, Any] = {
            "model": self._litellm_model(),
            "prompt": prompt,
            "n": 1,
            "timeout": math.ceil(self.settings.timeout),
        }
        if self.settings.api_key:
            request_kwargs["api_key"] = self.settings.api_key

        if self.settings.provider in GOOGLE_ALL_PROVIDERS:
            request_kwargs["aspect_ratio"] = self.settings.aspect_ratio
        else:
            request_kwargs["size"] = self.settings.size
            request_kwargs["quality"] = self.settings.quality

        response = cast(ImageResponse, litellm.image_generation(**request_kwargs))
        if not response.data:
            raise ImageGenerationError("The image provider returned no image")

        first_item = response.data[0]
        encoded_b64 = self._read_attr_or_key(first_item, "b64_json")
        if isinstance(encoded_b64, str) and encoded_b64:
            return self._decode_base64(encoded_b64, media_type="image/png")

        image_url = self._read_attr_or_key(first_item, "url")
        if isinstance(image_url, str) and image_url:
            return self._download_image(image_url)

        raise ImageGenerationError("The image provider returned no usable image data")

    def _extract_completion_image_url(self, response: Any) -> str:
        """Extract an image reference from LiteLLM's multimodal completion response."""
        choices = self._as_sequence(self._read_attr_or_key(response, "choices"))
        if not choices:
            raise ImageGenerationError("The completion provider returned no choices")

        choice = choices[0]
        message = self._read_attr_or_key(choice, "message")

        # LiteLLM's Gemini adapter normally places generated images in message.images.
        for image in self._as_sequence(self._read_attr_or_key(message, "images")):
            image_ref = self._image_reference_from_part(image)
            if image_ref:
                return image_ref

        # Some LiteLLM versions/providers return image blocks inside message.content.
        content = self._read_attr_or_key(message, "content")
        for part in self._as_sequence(content):
            image_ref = self._image_reference_from_part(part)
            if image_ref:
                return image_ref
        if isinstance(content, str) and content.startswith("data:image/"):
            return content

        finish_reason = self._read_attr_or_key(choice, "finish_reason")
        image_count = len(self._as_sequence(self._read_attr_or_key(message, "images")))
        content_type = type(content).__name__
        raise ImageGenerationError(
            f"Model '{self.settings.model}' returned no image output "
            f"(finish_reason={finish_reason!r}, message_images={image_count}, "
            f"content_type={content_type})."
        )

    @classmethod
    def _image_reference_from_part(cls, part: object) -> str | None:
        """Read common LiteLLM/Gemini image URL and inline-data block shapes."""
        image_url = cls._read_attr_or_key(part, "image_url")
        if isinstance(image_url, str) and image_url:
            return image_url
        nested_url = cls._read_attr_or_key(image_url, "url")
        if isinstance(nested_url, str) and nested_url:
            return nested_url

        for inline_key in ("inline_data", "inlineData"):
            inline_data = cls._read_attr_or_key(part, inline_key)
            encoded = cls._read_attr_or_key(inline_data, "data")
            if isinstance(encoded, str) and encoded:
                media_type = (
                    cls._read_attr_or_key(inline_data, "mime_type")
                    or cls._read_attr_or_key(inline_data, "mimeType")
                    or "image/png"
                )
                if isinstance(media_type, str) and media_type.startswith("image/"):
                    return f"data:{media_type};base64,{encoded}"

        for key in ("url", "data"):
            value = cls._read_attr_or_key(part, key)
            if isinstance(value, str) and (
                value.startswith("data:image/")
                or value.startswith("https://")
                or value.startswith("http://")
            ):
                return value
        return None

    @staticmethod
    def _as_sequence(value: object) -> list[object]:
        if isinstance(value, list):
            return value
        if isinstance(value, tuple):
            return list(value)
        return []

    def _resolve_image_reference(self, image_ref: str) -> GeneratedImage:
        """Convert either an inline base64 data URI or an HTTP URL into GeneratedImage."""
        if image_ref.startswith("data:"):
            if "," not in image_ref:
                raise ImageGenerationError("Malformed data URI returned by image provider")
            header, b64_payload = image_ref.split(",", 1)
            media_type = header.removeprefix("data:").split(";", 1)[0] or "image/png"
            return self._decode_base64(b64_payload, media_type=media_type)

        return self._download_image(image_ref)

    @staticmethod
    def _decode_base64(encoded: str, *, media_type: str) -> GeneratedImage:
        """Decode a base64 string into validated image bytes."""
        try:
            raw_bytes = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError) as error:
            raise ImageGenerationError("The image provider returned invalid base64 data") from error
        return GeneratedImage(content=raw_bytes, media_type=media_type)

    def _download_image(self, image_url: str) -> GeneratedImage:
        """Download a temporary provider image URL before expiration."""
        try:
            response = httpx.get(
                image_url,
                follow_redirects=True,
                timeout=self.settings.timeout,
            )
            response.raise_for_status()
        except httpx.HTTPError as error:
            status_code = getattr(
                getattr(error, "response", None),
                "status_code",
                None,
            )
            logger.exception(
                "Generated image download failed (status=%s, error=%s): %s",
                status_code,
                type(error).__name__,
                error,
            )
            raise ImageGenerationError(
                f"The generated image could not be downloaded"
                f"{f' (HTTP {status_code})' if status_code else ''}"
            ) from error

        media_type = response.headers.get("content-type", "image/png").split(";", 1)[0].strip()
        if not media_type.startswith("image/"):
            raise ImageGenerationError("The image provider returned a non-image asset")
        return GeneratedImage(content=response.content, media_type=media_type)

    @staticmethod
    def _read_attr_or_key(target: object, key: str) -> object:
        """Safely read a field from either a Mapping or an arbitrary object."""
        if target is None:
            return None
        if isinstance(target, Mapping):
            return target.get(key)
        return getattr(target, key, None)