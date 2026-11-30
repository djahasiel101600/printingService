import json

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Audit Django superusers without changing their privileges."

    def add_arguments(self, parser):
        parser.add_argument(
            "--json", action="store_true", dest="as_json",
            help="Emit a machine-readable report.",
        )
        parser.add_argument(
            "--fail-on-risk", action="store_true",
            help="Exit non-zero when role/staff mismatches need review.",
        )

    def handle(self, *args, **options):
        User = get_user_model()
        rows = []
        risky = 0
        users = User.objects.filter(is_superuser=True).select_related().order_by("email")
        for user in users:
            findings = []
            if user.role != User.Role.ADMIN:
                findings.append("superuser_without_shop_admin_role")
                risky += 1
            if not user.is_staff:
                findings.append("superuser_without_django_admin_access")
                risky += 1
            if not user.is_active:
                findings.append("inactive_superuser")
                risky += 1
            rows.append({
                "id": user.pk,
                "email": user.email,
                "role": user.role,
                "is_active": user.is_active,
                "is_staff": user.is_staff,
                "last_login": user.last_login.isoformat() if user.last_login else None,
                "findings": findings,
            })

        report = {
            "superuser_count": len(rows),
            "review_required": risky > 0,
            "users": rows,
            "note": "Audit only; no privileges were changed.",
        }
        if options["as_json"]:
            self.stdout.write(json.dumps(report, indent=2))
        else:
            self.stdout.write(f"Superusers: {len(rows)}")
            for row in rows:
                finding_text = ", ".join(row["findings"]) or "no role/staff mismatch"
                self.stdout.write(
                    f"- {row['email']} role={row['role']} active={row['is_active']} "
                    f"staff={row['is_staff']}: {finding_text}"
                )
            self.stdout.write("No privileges were changed.")
        if options["fail_on_risk"] and risky:
            raise CommandError("Superuser audit found accounts requiring review.")
