"""Validation and storage for lesson primary media assets."""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from dotenv import dotenv_values
from fastapi import HTTPException, UploadFile
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.api_routers.api_common import PUBLIC
from backend.models.lesson import Lesson
from backend.utils.logging_utils import get_logger

MEDIA_ASSET_DIRECTORY = PUBLIC / "media-assets"
LEGACY_MEDIA_ASSET_URL_PREFIX = "/media-assets/"
GENERATED_MEDIA_ASSET_URL_PREFIX = "/media-assets/generated-assets/"
SIMULATED_MEDIA_ASSET_URL_PREFIX = "/media-assets/simulated-assets/"
UPLOADED_MEDIA_ASSET_URL_PREFIX = "/media-assets/uploaded-assets/"
MAX_MEDIA_ASSET_BYTES = 10 * 1024 * 1024
ALLOWED_MEDIA_TYPES = {
    "image/avif": ".avif",
    "image/gif": ".gif",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "video/mp4": ".mp4",
    "video/ogg": ".ogv",
    "video/webm": ".webm",
}
MANAGED_UUID_ASSET_NAME = re.compile(
    r"^[0-9a-f]{32}\.(?:avif|gif|jpg|mp4|ogv|ogg|png|webm|webp)$"
)
MANAGED_KEY_ASSET_NAME = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._-]{0,159}\.(?:avif|gif|jpg|mp4|ogv|ogg|png|webm|webp)$"
)
YOUTUBE_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
YOUTUBE_HOSTS = {
    "m.youtube.com",
    "music.youtube.com",
    "www.youtube.com",
    "www.youtube-nocookie.com",
    "youtube-nocookie.com",
    "youtube.com",
    "youtu.be",
    "www.youtu.be",
}
logger = get_logger("backend.services.lesson_media")


def normalize_youtube_video_url(value: str | None) -> str | None:
    """Normalize a supported YouTube URL to a canonical watch URL."""
    if value is None:
        return None
    normalized = value.strip()
    if not normalized:
        return None
    if len(normalized) > 500 or any(ord(char) < 32 for char in normalized):
        raise ValueError("YouTube URL must be at most 500 valid characters")
    try:
        parsed = urlsplit(normalized)
    except ValueError as error:
        raise ValueError("YouTube URL must be an absolute HTTP or HTTPS URL") from error
    host = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme not in {"http", "https"} or host not in YOUTUBE_HOSTS:
        raise ValueError("Primary video must be a valid YouTube URL")

    path_parts = [part for part in parsed.path.split("/") if part]
    video_id = ""
    query_values = {
        item.split("=", 1)[0]: item.split("=", 1)[1]
        for item in parsed.query.split("&")
        if "=" in item
    }
    if host in {"youtu.be", "www.youtu.be"} and path_parts:
        video_id = path_parts[0]
    elif path_parts and path_parts[0] == "watch":
        video_id = query_values.get("v", "")
    elif len(path_parts) >= 2 and path_parts[0] in {"embed", "live", "shorts"}:
        video_id = path_parts[1]

    if not YOUTUBE_VIDEO_ID.fullmatch(video_id):
        raise ValueError("YouTube URL must contain a valid video ID")
    return f"https://www.youtube.com/watch?v={video_id}"


def valid_youtube_video_url(value: str | None) -> str | None:
    """Return a canonical YouTube URL, suppressing invalid stored values."""
    try:
        return normalize_youtube_video_url(value)
    except ValueError:
        return None


def media_asset_origin() -> str | None:
    """Return DOMAIN as an absolute origin for browser-facing media URLs."""
    domain = os.getenv("DOMAIN") or dotenv_values(".env").get("DOMAIN")
    if not domain:
        return None
    normalized = domain.strip().rstrip("/")
    parsed = urlsplit(normalized if "://" in normalized else f"//{normalized}")
    if parsed.scheme not in {"", "http", "https"} or not parsed.netloc:
        return None
    if parsed.scheme:
        return f"{parsed.scheme}://{parsed.netloc}"
    hostname = parsed.hostname or ""
    scheme = "http" if hostname in {"localhost", "127.0.0.1", "::1"} else "https"
    return f"{scheme}://{parsed.netloc}"


class LessonMediaService:
    """Validate remote media URLs and persist uploaded lesson assets."""

    def __init__(
        self,
        directory: Path = MEDIA_ASSET_DIRECTORY,
        *,
        max_bytes: int = MAX_MEDIA_ASSET_BYTES,
    ):
        if max_bytes < 1:
            raise ValueError("max_bytes must be positive")
        self.directory = directory
        self.generated_directory = directory / "generated-assets"
        self.simulated_directory = directory / "simulated-assets"
        self.uploaded_directory = directory / "uploaded-assets"
        self.max_bytes = max_bytes
        self._asset_backups: dict[Path, bytes] = {}

    def validate_url(self, value: str | None) -> str | None:
        """Return a normalized HTTP(S) URL, or ``None`` to clear media."""
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            return None
        if len(normalized) > 500 or any(ord(char) < 32 for char in normalized):
            raise HTTPException(422, "Media URL must be at most 500 valid characters")
        try:
            parsed = urlsplit(normalized)
        except ValueError as error:
            raise HTTPException(
                422,
                "Media URL must be an absolute HTTP or HTTPS URL",
            ) from error
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise HTTPException(422, "Media URL must be an absolute HTTP or HTTPS URL")
        origin = media_asset_origin()
        if origin:
            configured_origin = urlsplit(origin)
            if (
                parsed.scheme.lower() == configured_origin.scheme.lower()
                and parsed.netloc.lower() == configured_origin.netloc.lower()
                and parsed.path.startswith("/media-assets/")
            ):
                return parsed.path
        return normalized

    async def save_upload(
        self,
        upload: UploadFile,
        lesson_key: str,
        language_code: str,
    ) -> str:
        """Save a supported image or video upload and return its public URL."""
        content_type = (upload.content_type or "").lower()
        try:
            chunks: list[bytes] = []
            total = 0
            while chunk := await upload.read(64 * 1024):
                total += len(chunk)
                if total > self.max_bytes:
                    raise HTTPException(
                        413,
                        f"Media upload exceeds the {self.max_bytes // (1024 * 1024)} MB limit",
                    )
                chunks.append(chunk)
            return self._save_bytes(
                b"".join(chunks),
                content_type,
                self.uploaded_directory,
                UPLOADED_MEDIA_ASSET_URL_PREFIX,
                filename_stem=self._lesson_filename_stem(lesson_key, language_code),
            )
        finally:
            await upload.close()

    def save_generated_bytes(
        self,
        content: bytes,
        lesson_key: str,
        language_code: str,
        content_type: str = "image/png",
        *,
        overwrite: bool = True,
    ) -> str:
        """Validate and save an AI-generated media asset."""
        return self._save_bytes(
            content,
            content_type,
            self.generated_directory,
            GENERATED_MEDIA_ASSET_URL_PREFIX,
            filename_stem=self._lesson_filename_stem(lesson_key, language_code),
            overwrite=overwrite,
        )

    def save_simulation_generated_bytes(
        self,
        content: bytes,
        simulation_run_id: str,
        content_type: str = "image/png",
    ) -> str:
        """Save a generated simulation projection for one immutable run."""
        return self._save_bytes(
            content,
            content_type,
            self.simulated_directory,
            SIMULATED_MEDIA_ASSET_URL_PREFIX,
            filename_stem=self._safe_filename_stem(
                f"simulation_{simulation_run_id}"
            ),
            overwrite=True,
        )

    def find_simulation_cached_asset(
        self,
        cache_key: str,
    ) -> tuple[str, str] | None:
        """Return a valid content-addressed simulation image, if present."""
        safe_key = self._validate_simulation_cache_key(cache_key)
        for content_type, extension in ALLOWED_MEDIA_TYPES.items():
            if not content_type.startswith("image/"):
                continue
            path = self.simulated_directory / f"simulation_{safe_key}{extension}"
            try:
                content = path.read_bytes()
            except FileNotFoundError:
                continue
            except OSError as error:
                raise HTTPException(
                    500,
                    f"Unable to read cached simulation image: {path.name}",
                ) from error
            if self._has_expected_signature(content_type, content):
                return (
                    f"{SIMULATED_MEDIA_ASSET_URL_PREFIX}{path.name}",
                    content_type,
                )
            logger.warning(
                "Ignoring invalid cached simulation image: %s",
                path,
            )
        return None

    def save_simulation_cached_bytes(
        self,
        content: bytes,
        cache_key: str,
        content_type: str = "image/png",
    ) -> str:
        """Store one content-addressed simulation image without duplication."""
        safe_key = self._validate_simulation_cache_key(cache_key)
        try:
            return self._save_bytes(
                content,
                content_type,
                self.simulated_directory,
                SIMULATED_MEDIA_ASSET_URL_PREFIX,
                filename_stem=f"simulation_{safe_key}",
                overwrite=False,
            )
        except HTTPException as error:
            if error.status_code != 409:
                raise
            cached = self.find_simulation_cached_asset(safe_key)
            if cached is None:
                raise
            return cached[0]

    @staticmethod
    def _validate_simulation_cache_key(cache_key: str) -> str:
        normalized = cache_key.strip().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", normalized):
            raise HTTPException(422, "Simulation image cache key is invalid")
        return normalized

    def replace_lesson_media(
        self,
        db: Session,
        lesson: Lesson,
        media_url: str | None,
    ) -> None:
        """Persist a lesson media URL and remove its previous managed asset."""
        previous_url = lesson.primary_media_url
        lesson.primary_media_url = media_url
        try:
            db.commit()
        except SQLAlchemyError:
            db.rollback()
            self._discard_saved_asset(media_url)
            raise
        asset_path = self._asset_path(media_url)
        if asset_path is not None:
            self._asset_backups.pop(asset_path, None)
        if (
            previous_url != media_url
            and not self._is_referenced_by_another_lesson(db, lesson, previous_url)
        ):
            self.delete_local_asset(previous_url)

    def set_lesson_media_if_empty(
        self,
        db: Session,
        lesson_id: int,
        lesson_key: str,
        language_code: str,
        content: bytes,
        content_type: str,
    ) -> str | None:
        """Store a generated image only after a NULL-guarded update claims the lesson."""
        extension = ALLOWED_MEDIA_TYPES.get(content_type.lower())
        if extension is None:
            raise HTTPException(415, "Media type is not supported")
        filename = f"{self._lesson_filename_stem(lesson_key, language_code)}{extension}"
        media_url = f"{GENERATED_MEDIA_ASSET_URL_PREFIX}{filename}"
        saved = False
        try:
            # Claim only NULL rows before writing so concurrent admin media wins.
            updated_id = db.scalar(
                update(Lesson)
                .where(
                    Lesson.id == lesson_id,
                    Lesson.key == lesson_key,
                    Lesson.language_code == language_code,
                    Lesson.primary_media_url.is_(None),
                )
                .values(primary_media_url=media_url)
                .returning(Lesson.id)
            )
            if updated_id is None:
                db.rollback()
                return None
            self.save_generated_bytes(
                content, lesson_key, language_code, content_type, overwrite=False
            )
            saved = True
            db.commit()
        except (SQLAlchemyError, HTTPException, OSError):
            db.rollback()
            if saved:
                logger.warning(
                    "Lesson image database update failed; generated file remains at %s",
                    media_url,
                )
            raise
        return media_url

    def attach_existing_generated_asset_if_empty(
        self,
        db: Session,
        lesson_id: int,
        lesson_key: str,
        language_code: str,
    ) -> str | None:
        """Attach a valid pre-existing generated image without replacing files."""
        stem = self._lesson_filename_stem(lesson_key, language_code)
        candidates: list[tuple[float, str]] = []
        for content_type, extension in ALLOWED_MEDIA_TYPES.items():
            if not content_type.startswith("image/"):
                continue
            path = self.generated_directory / f"{stem}{extension}"
            try:
                stat = path.stat()
                content = path.read_bytes()
            except FileNotFoundError:
                continue
            except OSError as error:
                raise HTTPException(
                    500,
                    f"Unable to read existing generated lesson image: {path.name}",
                ) from error
            if not self._has_expected_signature(content_type, content):
                logger.warning("Ignoring invalid existing lesson image: %s", path)
                continue
            candidates.append((
                stat.st_mtime,
                f"{GENERATED_MEDIA_ASSET_URL_PREFIX}{path.name}",
            ))

        if not candidates:
            return None

        media_url = max(candidates, key=lambda item: item[0])[1]
        try:
            # Never attach a cached file over media set by an admin meanwhile.
            updated_id = db.scalar(
                update(Lesson)
                .where(
                    Lesson.id == lesson_id,
                    Lesson.key == lesson_key,
                    Lesson.language_code == language_code,
                    Lesson.primary_media_url.is_(None),
                )
                .values(primary_media_url=media_url)
                .returning(Lesson.id)
            )
            if updated_id is None:
                db.rollback()
                return None
            db.commit()
        except SQLAlchemyError:
            db.rollback()
            raise
        return media_url

    def _discard_saved_asset(self, media_url: str | None) -> None:
        if not self._restore_asset(media_url):
            self.delete_local_asset(media_url)

    @staticmethod
    def _is_referenced_by_another_lesson(
        db: Session,
        lesson: Lesson,
        media_url: str | None,
    ) -> bool:
        if not media_url or not media_url.startswith((
            GENERATED_MEDIA_ASSET_URL_PREFIX,
            SIMULATED_MEDIA_ASSET_URL_PREFIX,
            UPLOADED_MEDIA_ASSET_URL_PREFIX,
            LEGACY_MEDIA_ASSET_URL_PREFIX,
        )):
            return False
        other_lesson_id = db.scalar(
            select(Lesson.id)
            .where(
                Lesson.primary_media_url == media_url,
                Lesson.id != lesson.id,
            )
            .limit(1)
        )
        return other_lesson_id is not None

    def _save_bytes(
        self,
        content: bytes,
        content_type: str,
        directory: Path,
        url_prefix: str,
        *,
        filename_stem: str | None = None,
        overwrite: bool = True,
    ) -> str:
        """Validate and save media bytes in the source-specific directory."""
        extension = ALLOWED_MEDIA_TYPES.get(content_type.lower())
        if extension is None:
            raise HTTPException(415, "Media type is not supported")
        if not content:
            raise HTTPException(422, "The media file is empty")
        if len(content) > self.max_bytes:
            raise HTTPException(
                413,
                f"Media exceeds the {self.max_bytes // (1024 * 1024)} MB limit",
            )
        if not self._has_expected_signature(content_type.lower(), content):
            raise HTTPException(415, "The file does not match its media type")

        filename = f"{filename_stem or uuid4().hex}{extension}"
        path = directory / filename
        if not overwrite:
            try:
                directory.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as target:
                    target.write(content)
            except FileExistsError as error:
                raise HTTPException(
                    409, f"Media file already exists; refusing to overwrite: {filename}"
                ) from error
            except OSError as error:
                raise HTTPException(500, "Unable to store the media asset") from error
            return f"{url_prefix}{filename}"

        previous_content: bytes | None = None
        try:
            directory.mkdir(parents=True, exist_ok=True)
            if filename_stem and path.exists():
                previous_content = path.read_bytes()
            path.write_bytes(content)
            if previous_content is not None:
                self._asset_backups[path] = previous_content
        except OSError as error:
            if previous_content is not None:
                try:
                    path.write_bytes(previous_content)
                except OSError:
                    logger.warning("Unable to restore media asset after write failure: %s", path)
            else:
                self._remove_path(path)
            raise HTTPException(500, "Unable to store the media asset") from error
        return f"{url_prefix}{path.name}"

    @staticmethod
    def _safe_filename_stem(lesson_key: str) -> str:
        """Create a safe, collision-resistant, readable filename from a lesson key."""
        key = lesson_key.strip()
        stem = re.sub(r"[^A-Za-z0-9._-]+", "-", key).strip(".-")
        if not stem:
            raise HTTPException(422, "Lesson key cannot be used for a media filename")
        if stem != key:
            key_hash = hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
            stem = f"{stem[:140]}-{key_hash}"
        return stem

    @classmethod
    def _lesson_filename_stem(
        cls,
        lesson_key: str,
        language_code: str,
    ) -> str:
        """Build a collision-safe filename stem for one lesson translation."""
        return cls._safe_filename_stem(f"{lesson_key}_{language_code}")

    def _asset_path(self, media_url: str | None) -> Path | None:
        if not media_url:
            return None
        for prefix, directory in (
            (GENERATED_MEDIA_ASSET_URL_PREFIX, self.generated_directory),
            (SIMULATED_MEDIA_ASSET_URL_PREFIX, self.simulated_directory),
            (UPLOADED_MEDIA_ASSET_URL_PREFIX, self.uploaded_directory),
            (LEGACY_MEDIA_ASSET_URL_PREFIX, self.directory),
        ):
            if media_url.startswith(prefix):
                return directory / media_url.removeprefix(prefix)
        return None

    def _restore_asset(self, media_url: str | None) -> bool:
        path = self._asset_path(media_url)
        if path is None:
            return False
        backup = self._asset_backups.pop(path, None)
        if backup is None:
            return False
        try:
            path.write_bytes(backup)
        except OSError:
            logger.warning("Unable to restore previous media asset: %s", path)
            return False
        return True

    @staticmethod
    def _has_expected_signature(content_type: str, content: bytes) -> bool:
        """Reject files whose bytes do not match the declared media type."""
        signature_matches = {
            "image/gif": content.startswith((b"GIF87a", b"GIF89a")),
            "image/jpeg": content.startswith(b"\xff\xd8\xff"),
            "image/png": content.startswith(b"\x89PNG\r\n\x1a\n"),
            "image/webp": content[:4] == b"RIFF" and content[8:12] == b"WEBP",
            "image/avif": content[4:12] in {b"ftypavif", b"ftypavis"},
            "video/mp4": content[4:8] == b"ftyp",
            "video/ogg": content.startswith(b"OggS"),
            "video/webm": content.startswith(b"\x1a\x45\xdf\xa3"),
        }
        return signature_matches.get(content_type, False)

    def delete_local_asset(self, media_url: str | None) -> None:
        """Delete a previously uploaded local asset without following user paths."""
        asset_locations = (
            (GENERATED_MEDIA_ASSET_URL_PREFIX, self.generated_directory),
            (SIMULATED_MEDIA_ASSET_URL_PREFIX, self.simulated_directory),
            (UPLOADED_MEDIA_ASSET_URL_PREFIX, self.uploaded_directory),
            (LEGACY_MEDIA_ASSET_URL_PREFIX, self.directory),
        )
        for prefix, directory in asset_locations:
            if not media_url or not media_url.startswith(prefix):
                continue
            filename = media_url.removeprefix(prefix)
            pattern = (
                MANAGED_KEY_ASSET_NAME
                if prefix in {
                    GENERATED_MEDIA_ASSET_URL_PREFIX,
                    SIMULATED_MEDIA_ASSET_URL_PREFIX,
                    UPLOADED_MEDIA_ASSET_URL_PREFIX,
                }
                else MANAGED_UUID_ASSET_NAME
            )
            if not pattern.fullmatch(filename) and not (
                prefix == UPLOADED_MEDIA_ASSET_URL_PREFIX
                and MANAGED_UUID_ASSET_NAME.fullmatch(filename)
            ):
                return
            path = (directory / filename).resolve()
            if path.parent != directory.resolve() or path.name != filename:
                return
            self._remove_path(path)
            return

    @staticmethod
    def _remove_path(path: Path) -> None:
        """Remove a generated asset without masking the original request."""
        try:
            path.unlink(missing_ok=True)
        except OSError:
            logger.warning("Unable to remove stale lesson media asset: %s", path)
