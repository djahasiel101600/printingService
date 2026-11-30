import os
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import SimpleTestCase, override_settings

from print_service.production_checks import validate_production_settings


class ProductionConfigurationTests(SimpleTestCase):
    def test_checks_are_skipped_outside_production(self):
        with override_settings(PRODUCTION_MODE=False):
            self.assertEqual(validate_production_settings(), [])

    def test_command_reports_skipped_outside_production(self):
        stdout = StringIO()
        with override_settings(PRODUCTION_MODE=False), patch(
            "apps.accounts.management.commands.validate_production.validate_production_settings",
            return_value=[],
        ):
            call_command("validate_production", stdout=stdout)
        self.assertIn("skipped outside production", stdout.getvalue())

    @override_settings(PRODUCTION_MODE=True)
    def test_command_reports_valid_in_production(self):
        stdout = StringIO()
        with patch(
            "apps.accounts.management.commands.validate_production.validate_production_settings",
            return_value=[],
        ):
            call_command("validate_production", stdout=stdout)
        self.assertIn("Production configuration is valid.", stdout.getvalue())
        self.assertNotIn("skipped", stdout.getvalue())

    @override_settings(PRODUCTION_MODE=True)
    @patch.dict(os.environ, {
        "SECRET_KEY": "dev-insecure-secret-key-change-me",
        "DB_PASSWORD": "",
    })
    def test_unsafe_defaults_are_reported_without_secret_values(self):
        with override_settings(
            DATABASES={"default": {
                "ENGINE": "django.db.backends.sqlite3",
                "PASSWORD": "",
            }},
            REDIS_URL="redis://127.0.0.1:6379/0",
            CACHE_REDIS_URL="redis://127.0.0.1:6379/0",
            CELERY_BROKER_URL="redis://127.0.0.1:6379/0",
            CELERY_RESULT_BACKEND="redis://127.0.0.1:6379/0",
        ):
            errors = validate_production_settings(force=True)
        joined = "\n".join(errors)
        self.assertIn("SECRET_KEY", joined)
        self.assertIn("PostgreSQL", joined)
        self.assertIn("PAYMONGO_MOCK_MODE", joined)
        self.assertIn("Redis", joined)
        self.assertNotIn("dev-insecure-secret-key-change-me", joined)

    def test_complete_production_configuration_passes(self):
        env = {
            "SECRET_KEY": "aB3dE6gH9jK2mN5pQ8sT1vW4xY7zA0cD2fG5hJ8kL1nM4pQ7rS0tU3vW6xY9z",
            "DB_PASSWORD": "strong-database-password",
            "PAYMONGO_SECRET_KEY": "sk_live_example",
            "PAYMONGO_WEBHOOK_SECRET": "webhook-secret-value",
            "METRICS_TOKEN": "metrics-token-with-enough-unique-entropy-1234567890",
        }
        with patch.dict(os.environ, env, clear=False), override_settings(
            PRODUCTION_MODE=True,
            DEBUG=False,
            SECRET_KEY=env["SECRET_KEY"],
            DATABASES={"default": {"ENGINE": "django.db.backends.postgresql", "PASSWORD": env["DB_PASSWORD"]}},
            PAYMONGO_MOCK_MODE=False,
            EPSON_MOCK_MODE=False,
            PAYMONGO_SIMULATION_ENABLED=False,
            PAYMONGO_SECRET_KEY=env["PAYMONGO_SECRET_KEY"],
            PAYMONGO_WEBHOOK_SECRET=env["PAYMONGO_WEBHOOK_SECRET"],
            EPSON_API_KEY="epson-key",
            EPSON_CLIENT_ID="epson-client",
            EPSON_CLIENT_SECRET="epson-secret",
            REDIS_URL="redis://:strong-redis-password@redis:6379/0",
            CELERY_BROKER_URL="redis://:strong-redis-password@redis:6379/0",
            CELERY_RESULT_BACKEND="redis://:strong-redis-password@redis:6379/1",
            CACHE_REDIS_URL="redis://:strong-redis-password@redis:6379/2",
            FIELD_ENCRYPTION_KEY="6Q-sQTo4gakPvrPztdhE5DckkEvXKdFHe-09fYo3ee4=",
            EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
            EMAIL_HOST="smtp.example.com",
            EMAIL_NOTIFICATIONS_ENABLED=True,
            DEFAULT_FROM_EMAIL="shop@printshop.test",
            ALLOWED_HOSTS=["print.example.com"],
            CORS_ALLOWED_ORIGINS=["https://print.example.com"],
            CSRF_TRUSTED_ORIGINS=["https://print.example.com"],
            FRONTEND_URL="https://print.example.com",
            SECURE_SSL_REDIRECT=True,
            SECURE_HSTS_SECONDS=31536000,
            SECURE_HSTS_INCLUDE_SUBDOMAINS=True,
            SECURE_HSTS_PRELOAD=True,
            SESSION_COOKIE_SECURE=True,
            CSRF_COOKIE_SECURE=True,
            AUTH_COOKIE_SECURE=True,
            GUEST_COOKIE_SECURE=True,
            METRICS_ENABLED=True,
            METRICS_TOKEN=env["METRICS_TOKEN"],
        ):
            self.assertEqual(validate_production_settings(force=True), [])
