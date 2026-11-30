"""Account setup, staff access, and customer-directory tests."""
import hashlib
from datetime import timedelta
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.notifications.models import EmailOutbox
from apps.orders.models import Order
from apps.promotions.models import Promotion, PromotionEvent

from .models import EmailVerificationToken
from .services import VerificationError, claim_guest_orders, send_verification_email, verify_email_token

User = get_user_model()


class SetupFlowTests(TestCase):
    """GET reports whether setup is needed; POST creates the first admin once."""

    def setUp(self):
        self.api = APIClient()

    def _payload(self, email: str = "owner@print.local") -> dict:
        return {
            "email": email, "password": "s3cretpass!",
            "first_name": "Shop", "last_name": "Owner",
            "setup_token": settings.SETUP_TOKEN,
        }

    def test_status_reports_setup_needed_on_empty_database(self):
        response = self.api.get("/api/auth/setup/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["needs_setup"])

    def test_first_admin_creation_returns_tokens_and_admin_user(self):
        response = self.api.post("/api/auth/setup/", self._payload(), format="json")
        self.assertEqual(response.status_code, 201, response.content)

        body = response.json()
        self.assertIn("access", body)
        self.assertIn("refresh", body)
        self.assertEqual(body["user"]["email"], "owner@print.local")
        self.assertTrue(body["user"]["is_shop_admin"])

        user = User.objects.get(email="owner@print.local")
        self.assertEqual(user.role, User.Role.ADMIN)
        self.assertTrue(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.check_password("s3cretpass!"))

    def test_created_admin_can_log_in(self):
        self.api.post("/api/auth/setup/", self._payload(), format="json")

        login = self.api.post("/api/auth/token/", {
            "email": "owner@print.local", "password": "s3cretpass!",
        }, format="json")
        self.assertEqual(login.status_code, 200, login.content)
        token = login.json()["access"]

        me = self.api.get("/api/auth/me/", HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["role"], "admin")

    def test_endpoint_locks_after_first_admin(self):
        self.api.post("/api/auth/setup/", self._payload(), format="json")

        status = self.api.get("/api/auth/setup/")
        self.assertFalse(status.json()["needs_setup"])

        again = self.api.post("/api/auth/setup/", self._payload("second@print.local"), format="json")
        self.assertEqual(again.status_code, 403)
        self.assertEqual(User.objects.filter(role=User.Role.ADMIN).count(), 1)

    def test_setup_token_is_required_and_checked_before_validation(self):
        payload = self._payload()
        payload.pop("setup_token")
        missing = self.api.post("/api/auth/setup/", payload, format="json")
        self.assertEqual(missing.status_code, 403)
        wrong = self.api.post("/api/auth/setup/", {**self._payload(), "setup_token": "wrong"}, format="json")
        self.assertEqual(wrong.status_code, 403)
        self.assertFalse(User.objects.exists())

    def test_bootstrap_state_records_the_first_admin(self):
        from apps.accounts.models import BootstrapState

        response = self.api.post("/api/auth/setup/", self._payload(), format="json")
        self.assertEqual(response.status_code, 201, response.content)
        state = BootstrapState.get_solo()
        self.assertTrue(state.initialized)
        self.assertEqual(state.initialized_by.email, "owner@print.local")
        self.assertIsNotNone(state.initialized_at)

    def test_weak_password_rejected(self):
        response = self.api.post("/api/auth/setup/", {
            "email": "owner@print.local", "password": "short",
            "first_name": "Shop", "last_name": "Owner",
            "setup_token": settings.SETUP_TOKEN,
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.exists())


class AdminCustomerDirectoryTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.admin = User.objects.create(
            username="owner@print.local", email="owner@print.local", role=User.Role.ADMIN,
        )
        self.approver = User.objects.create(
            username="approver@print.local", email="approver@print.local", role=User.Role.APPROVER,
        )
        self.admin_client = APIClient()
        self.admin_client.force_authenticate(user=self.admin)

    def test_signup_is_visible_with_contact_details_and_order_count(self):
        signup = self.api.post("/api/auth/register/", {
            "email": "ada@example.com", "password": "s3cretpass!",
            "first_name": "Ada", "last_name": "Customer", "phone": "09171234567",
        }, format="json")
        self.assertEqual(signup.status_code, 201, signup.content)
        login = self.api.post("/api/auth/token/", {
            "email": "ada@example.com", "password": "s3cretpass!",
        }, format="json")
        self.assertEqual(login.status_code, 200, login.content)
        customer = User.objects.get(email="ada@example.com")
        Order.objects.create(
            user=customer, tracking_id="PSP-CUST-0001", subtotal=1800,
        )

        response = self.admin_client.get("/api/admin/customers/", {"page": 1})
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["count"], 1)
        record = body["results"][0]
        self.assertEqual(record["email"], "ada@example.com")
        self.assertEqual(record["first_name"], "Ada")
        self.assertEqual(record["last_name"], "Customer")
        self.assertEqual(record["phone"], "09171234567")
        self.assertEqual(record["order_count"], 1)
        self.assertIsNotNone(record["last_order_at"])
        self.assertIsNotNone(record["date_joined"])
        self.assertIsNotNone(record["last_login"])

    def test_registration_rejects_common_password(self):
        response = self.api.post("/api/auth/register/", {
            "email": "weak@example.com", "password": "password",
            "first_name": "Weak", "last_name": "Password",
        }, format="json")
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("password", response.json())
        self.assertFalse(User.objects.filter(email="weak@example.com").exists())

    def test_directory_is_admin_only_and_excludes_staff(self):
        User.objects.create(
            username="client@example.com", email="client@example.com", role=User.Role.CLIENT,
        )
        self.assertIn(self.api.get("/api/admin/customers/").status_code, (401, 403))
        approver_client = APIClient()
        approver_client.force_authenticate(user=self.approver)
        self.assertEqual(approver_client.get("/api/admin/customers/").status_code, 403)

        response = self.admin_client.get("/api/admin/customers/", {"page": 1})
        self.assertEqual([row["email"] for row in response.json()["results"]], [
            "client@example.com",
        ])

    def test_directory_paginates_and_searches_all_customers(self):
        User.objects.bulk_create([
            User(
                username=f"client{index}@example.com", email=f"client{index}@example.com",
                role=User.Role.CLIENT, first_name=f"Client {index}",
            )
            for index in range(26)
        ])
        first = self.admin_client.get("/api/admin/customers/", {
            "page": 1, "page_size": 25,
        })
        self.assertEqual(first.status_code, 200, first.content)
        self.assertEqual(len(first.json()["results"]), 25)
        self.assertEqual(first.json()["count"], 26)
        self.assertEqual(first.json()["num_pages"], 2)
        self.assertTrue(first.json()["has_next"])

        second = self.admin_client.get("/api/admin/customers/", {
            "page": 2, "page_size": 25,
        })
        self.assertEqual(len(second.json()["results"]), 1)
        self.assertFalse(second.json()["has_next"])

        search = self.admin_client.get("/api/admin/customers/", {
            "page": 1, "search": "Client 17",
        })
        self.assertEqual(search.json()["count"], 1)
        self.assertEqual(search.json()["results"][0]["email"], "client17@example.com")

    def test_legacy_typeahead_remains_a_twenty_item_list(self):
        User.objects.bulk_create([
            User(
                username=f"typeahead{index}@example.com", email=f"typeahead{index}@example.com",
                role=User.Role.CLIENT,
            )
            for index in range(25)
        ])
        response = self.admin_client.get("/api/admin/customers/")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertIsInstance(response.json(), list)
        self.assertEqual(len(response.json()), 20)
        self.assertEqual(response.json()[0]["email"], "typeahead0@example.com")


@override_settings(EMAIL_NOTIFICATIONS_ENABLED=True)
class EmailVerificationTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.user = User.objects.create(
            username="ada@example.com",
            email="ada@example.com",
            role=User.Role.CLIENT,
            first_name="Ada",
        )

    def guest_order(self, *, email="ada@example.com", method=Order.ContactMethod.EMAIL, deleted=False):
        order = Order.all_objects.create(
            guest_name="Guest",
            guest_contact_method=method,
            guest_contact_value=email,
            subtotal=1800,
            deleted_at=timezone.now() if deleted else None,
        )
        return order

    def test_registration_records_consent_attribution_and_hashed_token(self):
        promotion = Promotion.objects.create(
            name="Facebook launch",
            benefit_type=Promotion.BenefitType.PERCENTAGE,
            value=10,
            status=Promotion.Status.ACTIVE,
        )
        response = self.api.post("/api/auth/register/", {
            "email": "new-customer@example.com",
            "password": "s3cretpass!",
            "first_name": "Ada",
            "last_name": "Customer",
            "marketing_opt_in": True,
            "signup_source": "facebook",
            "signup_campaign": "launch",
            "signup_utm": {"utm_source": "facebook", "utm_campaign": "launch"},
            "promotion": promotion.slug,
        }, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        user = User.objects.get(email="new-customer@example.com")
        self.assertTrue(user.marketing_opt_in)
        self.assertIsNotNone(user.marketing_opt_in_at)
        self.assertEqual(user.signup_source, "facebook")
        self.assertEqual(user.signup_campaign, "launch")
        self.assertFalse(user.email_verified)
        self.assertTrue(PromotionEvent.objects.filter(
            promotion=promotion,
            user=user,
            event_type=PromotionEvent.EventType.SIGNUP,
        ).exists())

        token = EmailVerificationToken.objects.get(user=user)
        outbox = EmailOutbox.objects.get(template="emails/verify_email")
        raw_token = outbox.context["verify_url"].split("token=", 1)[1]
        self.assertEqual(token.token_hash, hashlib.sha256(raw_token.encode()).hexdigest())
        self.assertNotEqual(token.token_hash, raw_token)
        self.assertGreater(token.expires_at, timezone.now())

    def test_resending_invalidates_previous_unused_tokens(self):
        first_raw = send_verification_email(self.user)
        second_raw = send_verification_email(self.user)
        self.assertNotEqual(first_raw, second_raw)
        first = EmailVerificationToken.objects.get(
            token_hash=hashlib.sha256(first_raw.encode()).hexdigest(),
        )
        second = EmailVerificationToken.objects.get(
            token_hash=hashlib.sha256(second_raw.encode()).hexdigest(),
        )
        self.assertIsNotNone(first.used_at)
        self.assertIsNone(second.used_at)
        self.assertEqual(EmailOutbox.objects.filter(template="emails/verify_email").count(), 2)

    def test_verification_claims_matching_guest_orders_and_queues_welcome(self):
        matching = self.guest_order(email="ADA@example.com")
        other = self.guest_order(email="someone-else@example.com")
        phone = self.guest_order(email="ada@example.com", method=Order.ContactMethod.PHONE)
        deleted = self.guest_order(email="ada@example.com", deleted=True)
        raw_token = send_verification_email(self.user)

        with patch("apps.notifications.services.dispatch_email") as dispatch:
            with self.captureOnCommitCallbacks(execute=True):
                verified_user, claimed = verify_email_token(raw_token)

        self.user.refresh_from_db()
        matching.refresh_from_db()
        self.assertTrue(self.user.email_verified)
        self.assertIsNotNone(self.user.email_verified_at)
        self.assertEqual(claimed, [matching.tracking_id])
        self.assertEqual(matching.user, self.user)
        self.assertIsNone(other.user)
        self.assertIsNone(phone.user)
        self.assertIsNone(deleted.user)
        self.assertTrue(EmailOutbox.objects.filter(
            template="emails/welcome",
            recipient=self.user.email,
        ).exists())
        dispatch.assert_called_once()

    def test_expired_used_and_invalid_tokens_are_rejected(self):
        raw_token = send_verification_email(self.user)
        token = EmailVerificationToken.objects.get(
            token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
        )
        token.expires_at = timezone.now() - timedelta(seconds=1)
        token.save(update_fields=["expires_at"])
        with self.assertRaisesMessage(VerificationError, "expired"):
            verify_email_token(raw_token)

        token.expires_at = timezone.now() + timedelta(hours=1)
        token.save(update_fields=["expires_at"])
        verify_email_token(raw_token)
        with self.assertRaisesMessage(VerificationError, "already been used"):
            verify_email_token(raw_token)
        with self.assertRaisesMessage(VerificationError, "invalid"):
            verify_email_token("not-a-real-token")

    def test_claiming_requires_verification_and_can_target_one_tracking_id(self):
        first = self.guest_order(email="ada@example.com")
        second = self.guest_order(email="ada@example.com")
        with self.assertRaisesMessage(VerificationError, "Verify your email"):
            claim_guest_orders(self.user)

        self.user.email_verified = True
        self.user.save(update_fields=["email_verified"])
        claimed = claim_guest_orders(self.user, tracking_id=first.tracking_id.lower())
        self.assertEqual(claimed, [first.tracking_id])
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.user, self.user)
        self.assertIsNone(second.user)

    def test_resend_and_claim_endpoints_require_an_authenticated_account(self):
        self.assertEqual(self.api.post("/api/auth/verify-email/resend/", {}, format="json").status_code, 401)
        self.assertEqual(self.api.post("/api/auth/guest-orders/claim/", {}, format="json").status_code, 401)

        self.api.force_authenticate(user=self.user)
        order = self.guest_order()
        forbidden = self.api.post("/api/auth/guest-orders/claim/", {}, format="json")
        self.assertEqual(forbidden.status_code, 403)
        self.assertEqual(forbidden.json()["code"], "verification_required")

        resent = self.api.post("/api/auth/verify-email/resend/", {}, format="json")
        self.assertEqual(resent.status_code, 200, resent.content)
        self.assertEqual(EmailVerificationToken.objects.filter(user=self.user).count(), 1)

        self.user.email_verified = True
        self.user.save(update_fields=["email_verified"])
        claimed = self.api.post("/api/auth/guest-orders/claim/", {}, format="json")
        self.assertEqual(claimed.status_code, 200, claimed.content)
        self.assertEqual(claimed.json()["claimed_orders"], [order.tracking_id])

    def test_verification_endpoint_returns_user_and_claimed_orders(self):
        order = self.guest_order()
        raw_token = send_verification_email(self.user)
        response = self.api.post("/api/auth/verify-email/", {"token": raw_token}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()["email_verified"])
        self.assertEqual(response.json()["claimed_orders"], [order.tracking_id])
        self.assertTrue(response.json()["user"]["email_verified"])

    def test_marketing_consent_can_be_updated_with_timestamp(self):
        self.api.force_authenticate(user=self.user)
        response = self.api.patch("/api/auth/me/", {"marketing_opt_in": True}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.user.refresh_from_db()
        self.assertTrue(self.user.marketing_opt_in)
        self.assertIsNotNone(self.user.marketing_opt_in_at)

        response = self.api.patch("/api/auth/me/", {"marketing_opt_in": False}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.user.refresh_from_db()
        self.assertFalse(self.user.marketing_opt_in)
        self.assertIsNone(self.user.marketing_opt_in_at)

