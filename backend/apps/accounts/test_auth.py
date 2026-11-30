import json
from datetime import timedelta
from io import StringIO

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import BootstrapState
from apps.accounts.token_views import revoke_user_refresh_tokens

User = get_user_model()
ORIGIN = "http://localhost:5173"
PASSWORD = "strongpass123"


@override_settings(AUTH_COOKIE_SECURE=False)
class CookieAuthenticationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="ada@example.com", email="ada@example.com", password=PASSWORD,
            first_name="Ada",
        )
        self.api = APIClient(enforce_csrf_checks=True)

    def csrf(self):
        response = self.api.get("/api/auth/csrf/")
        self.assertEqual(response.status_code, 200, response.content)
        return response.cookies["csrftoken"].value

    def login(self):
        token = self.csrf()
        response = self.api.post(
            "/api/auth/cookie/",
            {"email": self.user.email, "password": PASSWORD},
            format="json",
            HTTP_ORIGIN=ORIGIN,
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response

    def refresh(self):
        return self.api.post(
            "/api/auth/cookie/refresh/", {}, format="json",
            HTTP_ORIGIN=ORIGIN,
            HTTP_X_CSRFTOKEN=self.api.cookies["csrftoken"].value,
        )

    @override_settings(AUTH_COOKIE_SECURE=True)
    def test_cookie_flags_short_access_lifetime_and_no_refresh_body(self):
        response = self.login()
        self.assertNotIn("refresh", response.json())
        cookie = response.cookies[settings.AUTH_COOKIE_NAME]
        self.assertTrue(cookie["httponly"])
        self.assertTrue(cookie["secure"])
        self.assertEqual(cookie["samesite"].lower(), "lax")
        self.assertEqual(cookie["path"], settings.AUTH_COOKIE_PATH)
        self.assertLessEqual(
            AccessToken(response.json()["access"])["exp"] - AccessToken(response.json()["access"])["iat"],
            int(timedelta(minutes=15).total_seconds()),
        )
        me = self.api.get(
            "/api/auth/me/",
            HTTP_AUTHORIZATION=f"Bearer {response.json()['access']}",
        )
        self.assertEqual(me.status_code, 200, me.content)

    def test_cookie_endpoints_require_csrf_and_a_trusted_origin(self):
        self.csrf()
        missing_csrf = self.api.post(
            "/api/auth/cookie/", {"email": self.user.email, "password": PASSWORD},
            format="json", HTTP_ORIGIN=ORIGIN,
        )
        self.assertEqual(missing_csrf.status_code, 403, missing_csrf.content)

        token = self.api.cookies["csrftoken"].value
        missing_origin = self.api.post(
            "/api/auth/cookie/", {"email": self.user.email, "password": PASSWORD},
            format="json", HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(missing_origin.status_code, 403, missing_origin.content)
        bad_origin = self.api.post(
            "/api/auth/cookie/", {"email": self.user.email, "password": PASSWORD},
            format="json", HTTP_ORIGIN="https://attacker.example", HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(bad_origin.status_code, 403, bad_origin.content)

    def test_refresh_rotates_cookie_and_rejects_replay(self):
        first = self.login()
        old_refresh = first.cookies[settings.AUTH_COOKIE_NAME].value
        rotated = self.refresh()
        self.assertEqual(rotated.status_code, 200, rotated.content)
        new_refresh = rotated.cookies[settings.AUTH_COOKIE_NAME].value
        self.assertNotEqual(old_refresh, new_refresh)
        self.assertNotIn("refresh", rotated.json())

        self.api.cookies[settings.AUTH_COOKIE_NAME] = old_refresh
        replay = self.refresh()
        self.assertEqual(replay.status_code, 401, replay.content)

    def test_logout_blacklists_the_refresh_cookie(self):
        login = self.login()
        refresh_token = login.cookies[settings.AUTH_COOKIE_NAME].value
        logout = self.api.post(
            "/api/auth/cookie/logout/", {}, format="json",
            HTTP_ORIGIN=ORIGIN,
            HTTP_X_CSRFTOKEN=self.api.cookies["csrftoken"].value,
        )
        self.assertEqual(logout.status_code, 200, logout.content)
        self.assertEqual(logout.cookies[settings.AUTH_COOKIE_NAME]["max-age"], 0)

        self.api.cookies[settings.AUTH_COOKIE_NAME] = refresh_token
        replay = self.refresh()
        self.assertEqual(replay.status_code, 401, replay.content)

    def test_legacy_bearer_exchange_issues_a_cookie_session(self):
        legacy = APIClient().post("/api/auth/token/", {
            "email": self.user.email, "password": PASSWORD,
        }, format="json")
        self.assertEqual(legacy.status_code, 200, legacy.content)
        self.csrf()
        exchanged = self.api.post(
            "/api/auth/cookie/exchange/", {}, format="json",
            HTTP_ORIGIN=ORIGIN,
            HTTP_X_CSRFTOKEN=self.api.cookies["csrftoken"].value,
            HTTP_AUTHORIZATION=f"Bearer {legacy.json()['access']}",
        )
        self.assertEqual(exchanged.status_code, 200, exchanged.content)
        self.assertIn(settings.AUTH_COOKIE_NAME, exchanged.cookies)
        self.assertNotIn("refresh", exchanged.json())

        with override_settings(LEGACY_BEARER_EXCHANGE_ENABLED=False):
            disabled = self.api.post(
                "/api/auth/cookie/exchange/", {}, format="json",
                HTTP_ORIGIN=ORIGIN,
                HTTP_X_CSRFTOKEN=self.api.cookies["csrftoken"].value,
                HTTP_AUTHORIZATION=f"Bearer {legacy.json()['access']}",
            )
            self.assertEqual(disabled.status_code, 403, disabled.content)

    def test_password_change_revokes_refresh_tokens(self):
        login = self.login()
        changed = self.api.post(
            "/api/auth/password/",
            {"current_password": PASSWORD, "new_password": "newstrongpass123"},
            format="json",
            HTTP_AUTHORIZATION=f"Bearer {login.json()['access']}",
        )
        self.assertEqual(changed.status_code, 200, changed.content)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("newstrongpass123"))
        self.assertEqual(self.refresh().status_code, 401)

    def test_role_demotion_removes_shop_access_and_revokes_refresh(self):
        owner = User.objects.create_user(
            username="owner@example.com", email="owner@example.com",
            password=PASSWORD, role=User.Role.ADMIN,
        )
        target = User.objects.create_user(
            username="admin@example.com", email="admin@example.com",
            password=PASSWORD, role=User.Role.ADMIN,
        )
        User.objects.create_user(
            username="other@example.com", email="other@example.com",
            password=PASSWORD, role=User.Role.ADMIN,
        )
        self.user = target
        login = self.login()
        owner_api = APIClient()
        owner_api.force_authenticate(user=owner)
        demoted = owner_api.patch(
            f"/api/admin/users/{target.pk}/", {"role": "approver"}, format="json",
        )
        self.assertEqual(demoted.status_code, 200, demoted.content)
        target.refresh_from_db()
        self.assertFalse(target.is_shop_admin)
        self.assertTrue(target.is_staff)
        self.assertEqual(self.refresh().status_code, 401)
        me = self.api.get(
            "/api/auth/me/",
            HTTP_AUTHORIZATION=f"Bearer {login.json()['access']}",
        )
        self.assertEqual(me.status_code, 200, me.content)
        self.assertFalse(me.json()["is_shop_admin"])

    def test_deactivation_and_staff_password_change_revoke_refresh(self):
        owner = User.objects.create_user(
            username="owner@example.com", email="owner@example.com",
            password=PASSWORD, role=User.Role.ADMIN,
        )
        User.objects.create_user(
            username="other@example.com", email="other@example.com",
            password=PASSWORD, role=User.Role.ADMIN,
        )
        self.user.role = User.Role.APPROVER
        self.user.save()
        login = self.login()
        owner_api = APIClient()
        owner_api.force_authenticate(user=owner)
        reset = owner_api.patch(
            f"/api/admin/users/{self.user.pk}/", {"password": "replacementpass123"},
            format="json",
        )
        self.assertEqual(reset.status_code, 200, reset.content)
        self.assertEqual(self.refresh().status_code, 401)

        self.user.set_password(PASSWORD)
        self.user.save()
        self.login()
        disabled = owner_api.delete(f"/api/admin/users/{self.user.pk}/")
        self.assertEqual(disabled.status_code, 200, disabled.content)
        self.assertEqual(self.refresh().status_code, 401)

    def test_superuser_flag_alone_does_not_grant_shop_admin_access(self):
        self.user.role = User.Role.APPROVER
        self.user.is_superuser = True
        self.user.save()
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_superuser)
        self.assertTrue(self.user.is_staff)
        self.assertFalse(self.user.is_shop_admin)
        self.assertTrue(self.user.can_review_orders)

    def test_revoke_all_outstanding_tokens_is_idempotent(self):
        login = self.login()
        self.assertEqual(revoke_user_refresh_tokens(self.user), 1)
        self.assertEqual(revoke_user_refresh_tokens(self.user), 0)
        self.assertEqual(self.refresh().status_code, 401)
        self.assertTrue(login.cookies[settings.AUTH_COOKIE_NAME].value)

    def test_setup_browser_flow_sets_cookie_without_bootstrap_superuser(self):
        token = self.csrf()
        response = self.api.post(
            "/api/auth/setup/",
            {
                "email": "first@example.com", "password": PASSWORD,
                "first_name": "First", "last_name": "Owner",
                "setup_token": settings.SETUP_TOKEN,
            },
            format="json", HTTP_ORIGIN=ORIGIN, HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertNotIn("refresh", response.json())
        self.assertIn(settings.AUTH_COOKIE_NAME, response.cookies)
        created = User.objects.get(email="first@example.com")
        self.assertTrue(created.is_shop_admin)
        self.assertFalse(created.is_superuser)
        self.assertTrue(BootstrapState.get_solo().initialized)


class SuperuserAuditTests(TestCase):
    def test_audit_is_read_only_and_reports_role_mismatches(self):
        intended = User.objects.create_user(
            username="root@example.com", email="root@example.com",
            password=PASSWORD, role=User.Role.ADMIN, is_superuser=True, is_staff=True,
        )
        mismatch = User.objects.create_user(
            username="former@example.com", email="former@example.com",
            password=PASSWORD, role=User.Role.APPROVER, is_superuser=True,
        )
        output = StringIO()
        call_command("audit_superusers", "--json", stdout=output)
        report = json.loads(output.getvalue())
        self.assertEqual(report["superuser_count"], 2)
        self.assertTrue(report["review_required"])
        users = {row["email"]: row for row in report["users"]}
        self.assertEqual(users["root@example.com"]["findings"], [])
        self.assertIn("superuser_without_shop_admin_role", users["former@example.com"]["findings"])
        intended.refresh_from_db()
        mismatch.refresh_from_db()
        self.assertTrue(intended.is_superuser)
        self.assertTrue(mismatch.is_superuser)
        self.assertFalse(mismatch.is_shop_admin)
