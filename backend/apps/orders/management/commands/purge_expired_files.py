import json

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.orders.services.retention import purge_expired_files


class Command(BaseCommand):
    help = "Report or purge files for eligible terminal orders (dry-run by default)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Actually clear and purge eligible files. Without this flag, only report them.",
        )
        parser.add_argument(
            "--retention-days",
            type=int,
            default=settings.FILE_RETENTION_DAYS,
            help="Days since the terminal order was last updated (default: configured retention).",
        )

    def handle(self, *args, **options):
        result = purge_expired_files(
            retention_days=options["retention_days"],
            dry_run=not options["apply"],
        )
        self.stdout.write(json.dumps(result, indent=2, sort_keys=True))
        if not options["apply"]:
            self.stdout.write(self.style.WARNING("Dry run only. Re-run with --apply to purge files."))
        elif result["failed"]:
            self.stdout.write(self.style.ERROR(f"Completed with {result['failed']} order failures."))
        else:
            self.stdout.write(self.style.SUCCESS("Expired-file purge complete."))
