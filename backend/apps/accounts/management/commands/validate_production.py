from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from print_service.production_checks import validate_production_settings


class Command(BaseCommand):
    help = "Validate production-only configuration and fail fast on unsafe settings."

    def add_arguments(self, parser):
        parser.add_argument(
            "--strict",
            action="store_true",
            help="Run production checks even when DJANGO_ENV is not production.",
        )

    def handle(self, *args, **options):
        errors = validate_production_settings(force=options["strict"])
        if errors:
            for error in errors:
                self.stderr.write(f"ERROR: {error}")
            raise CommandError("Production configuration validation failed.")
        if settings.PRODUCTION_MODE or options["strict"]:
            self.stdout.write(self.style.SUCCESS("Production configuration is valid."))
        else:
            self.stdout.write("Production configuration validation skipped outside production.")
