import json
import os
import threading
import time
from collections import OrderedDict

from redis import Redis
from redis.exceptions import RedisError

from backend.utils.logging_utils import get_logger

logger = get_logger(__name__)
REDIS_URL = os.getenv("REDIS_URL")
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", "")
redis_client = Redis.from_url(REDIS_URL, socket_connect_timeout=1, socket_timeout=1) if REDIS_URL else None
CONTENT_CACHE_PREFIX = "eudapolis:content:v6:"
AUTH_RATE_LIMIT = 20
AUTH_RATE_WINDOW_SECONDS = 300
AUTH_RATE_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
  redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return count
"""
_auth_attempts = OrderedDict()
_auth_lock = threading.Lock()


def get_json(key: str):
    """Return a cached JSON value, or None when Redis has no usable value."""
    if redis_client is None:
        return None
    try:
        value = redis_client.get(key)
    except RedisError as error:
        logger.warning("Redis cache read failed for %s: %s", key, error)
        return None
    if value is None:
        return None
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError) as error:
        logger.warning("Redis cache value is invalid for %s: %s", key, error)
        try:
            redis_client.delete(key)
        except RedisError as delete_error:
            logger.warning("Redis cache cleanup failed for %s: %s", key, delete_error)
        return None


def set_json(key: str, value, ttl: int) -> None:
    """Cache a JSON-serializable value for the requested TTL."""
    if redis_client is None:
        return
    try:
        redis_client.setex(
            key,
            ttl,
            json.dumps(value, ensure_ascii=False, separators=(",", ":")),
        )
    except (RedisError, TypeError, ValueError) as error:
        logger.warning("Redis cache write failed for %s: %s", key, error)


def invalidate_content_cache(languages: list[str]) -> None:
    """Invalidate localized content after an administrator changes lessons."""
    if redis_client is None or not languages:
        return
    try:
        for language in set(languages):
            keys = list(redis_client.scan_iter(match=f"{CONTENT_CACHE_PREFIX}{language}:*"))
            if keys:
                redis_client.delete(*keys)
    except RedisError as error:
        logger.warning("Redis content cache invalidation failed: %s", error)


def increment_auth_attempt(key: str) -> int:
    """Atomically increment an authentication attempt counter."""
    if redis_client is not None:
        return int(redis_client.eval(
            AUTH_RATE_SCRIPT,
            1,
            f"eudapolis:auth-rate:{key}",
            AUTH_RATE_WINDOW_SECONDS,
        ))

    now = time.monotonic()
    with _auth_lock:
        for item, attempts in list(_auth_attempts.items()):
            if not attempts or now - attempts[-1] >= AUTH_RATE_WINDOW_SECONDS:
                del _auth_attempts[item]
        attempts = [stamp for stamp in _auth_attempts.get(key, [])
                    if now - stamp < AUTH_RATE_WINDOW_SECONDS]
        attempts.append(now)
        _auth_attempts[key] = attempts
        _auth_attempts.move_to_end(key)
        if len(_auth_attempts) > 10000:
            _auth_attempts.popitem(last=False)
        return len(attempts)