"""Fixed-window request and token counters, shared across workers when Redis is enabled."""
import hashlib
import os
import secrets
import time
from functools import lru_cache
from threading import Lock

from redis import Redis, RedisError

_lock = Lock()
_counters = {}
_next_cleanup = 0


@lru_cache(maxsize=1)
def _redis(url):
    return Redis.from_url(url, socket_timeout=3, socket_connect_timeout=3)


def incr(key: str, amount: int, ttl: int) -> int:
    """Each key includes its window number. Expiry only cleans up old counters."""
    if url := os.getenv("REDIS_URL"):
        try:
            with _redis(url).pipeline() as pipe:
                count, _ = pipe.incr(key, amount).expire(key, ttl).execute()
                return count
        except RedisError:
            raise RuntimeError("Counter store unavailable") from None

    return _local_incr(key, amount, ttl)


def first_seen(key: str, ttl: int) -> bool:
    """Claim a webhook once. Retries must not extend its lifetime."""
    if url := os.getenv("REDIS_URL"):
        try:
            return bool(_redis(url).set(key, 1, nx=True, ex=ttl))
        except RedisError:
            raise RuntimeError("Counter store unavailable") from None
    return _local_incr(key, 1, ttl) == 1


def _local_incr(key, amount, ttl):
    global _next_cleanup
    now = time.time()
    with _lock:
        if now >= _next_cleanup:
            for old in [k for k, (_, expiry) in _counters.items() if expiry <= now]:
                del _counters[old]
            _next_cleanup = now + 60
        count, expiry = _counters.get(key, (0, 0))
        if expiry <= now:
            count, expiry = 0, now + ttl
        _counters[key] = (count + amount, expiry)
        return count + amount


def retry_after(ip: str) -> int:
    now = int(time.time())
    wait = 0
    for seconds, name, default in ((60, "RATE_PER_MINUTE", 20), (86400, "RATE_PER_DAY", 300)):
        window, elapsed = divmod(now, seconds)
        ttl = seconds - elapsed
        if incr(f"polyfact:rate:{seconds}:{window}:{ip}", 1, ttl) > int(os.getenv(name) or default):
            wait = ttl
    return wait


@lru_cache(maxsize=1)
def _salt(utc_day):
    return secrets.token_bytes(32)


def ip_hash(ip: str) -> str:
    salt = _salt(int(time.time()) // 86400)
    return hashlib.sha256(salt + ip.encode()).hexdigest()[:16]
