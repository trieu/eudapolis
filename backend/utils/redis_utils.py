import os
import threading
import time
from collections import OrderedDict

from redis import Redis
from redis.exceptions import RedisError


REDIS_URL = os.getenv("REDIS_URL")
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", "")
redis_client = Redis.from_url(REDIS_URL, socket_connect_timeout=1, socket_timeout=1) if REDIS_URL else None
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