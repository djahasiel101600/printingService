"""PostgreSQL test settings for locking and concurrency regression suites."""

import os

from .test_settings import *  # noqa: F401,F403

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("TEST_DB_NAME", "printservice_test"),
        "USER": os.getenv("TEST_DB_USER", "printservice"),
        "PASSWORD": os.getenv("TEST_DB_PASSWORD", "printservice"),
        "HOST": os.getenv("TEST_DB_HOST", "127.0.0.1"),
        "PORT": os.getenv("TEST_DB_PORT", "5432"),
        "CONN_MAX_AGE": 0,
    }
}
