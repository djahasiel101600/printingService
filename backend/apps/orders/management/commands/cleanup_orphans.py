import json

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.orders.services.retention import cleanup_orphans


class Command(BaseCommand):
    help = "Report or remove orphaned staging and private media files (dry-run by default)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Actually delete eligible orphaned files. Without this flag, only report them.",
        )
        parser.add_argument(
            "--min-age-hours",
            type=int,
            default=settings.ORPHAN_MIN_AGE_HOURS,
            help="Grace period for recently written files (default: configured orphan age).",
        )

    def handle(self, *args, **options):
        result = cleanup_orphans(
            min_age_hours=options["min_age_hours"],
            dry_run=not options["apply"],
        )
        self.stdout.write(json.dumps(result, indent=2, sort_keys=True))
        if not options["apply"]:
            self.stdout.write(self.style.WARNING("Dry run only. Re-run with --apply to delete files."))
        elif result["failed"]:
            self.stdout.write(self.style.ERROR(f"Completed with {result['failed']} deletion failures."))
        else:
            self.stdout.write(self.style.SUCCESS("Orphan cleanup complete."))
