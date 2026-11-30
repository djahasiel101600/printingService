"""Dependency checks for liveness and readiness probes."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import redis
from django.conf import settings
from django.core.cache import cache
from django.db import connections


def check_database() -> None:
    with connections["default"].cursor() as cursor:
        cursor.execute("SELECT 1")
        cursor.fetchone()


def check_redis() -> None:
    client = redis.Redis.from_url(
        settings.CACHE_REDIS_URL,
        socket_connect_timeout=2,
        socket_timeout=2,
    )
    try:
        client.ping()
    finally:
        client.close()


def check_cache() -> None:
    backend = settings.CACHES["default"]["BACKEND"]
    if backend == "django.core.cache.backends.redis.RedisCache":
        check_redis()
        return
    cache.set("readiness:probe", "ok", timeout=5)
    if cache.get("readiness:probe") != "ok":
        raise RuntimeError("cache probe failed")
    cache.delete("readiness:probe")


def check_media_writable() -> None:
    root = Path(settings.MEDIA_ROOT)
    root.mkdir(parents=True, exist_ok=True)
    descriptor, path = tempfile.mkstemp(prefix=".readiness-", dir=root)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(b"ok")
            handle.flush()
            os.fsync(handle.fileno())
    finally:
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass


def readiness_checks() -> dict[str, str]:
    checks = {}
    for name, check in (
        ("database", check_database),
        ("redis", check_cache),
        ("media", check_media_writable),
    ):
        try:
            check()
            checks[name] = "ok"
        except Exception as exc:
            checks[name] = f"failed:{type(exc).__name__}"
    return checks
