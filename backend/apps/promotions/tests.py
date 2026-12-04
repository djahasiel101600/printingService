import io
import json
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from pypdf import PdfWriter
from rest_framework.test import APIClient

from apps.catalogue.models import Product
from apps.orders.models import Order
from apps.orders.services.adjustments import adjust_order_price
from apps.orders.services.lifecycle import transition_order
from apps.orders.services.repricing import reprice_order
from apps.payments.models import Payment
from apps.promotions.models import (
    OrderPromotion,
    Promotion,
    PromotionCode,
    PromotionEvent,
    PromotionRedemption,
)
from apps.promotions.services import (
    PromotionError,
    evaluate_promotion,
    finalize_order_promotion,
    mark_order_promotion_redeemed,
    release_order_promotion,
    reserve_order_promotion,
)

User = get_user_model()


def pdf_upload() -> SimpleUploadedFile:
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    buffer = io.BytesIO()
    writer.write(buffer)
    return SimpleUploadedFile("offer.pdf", buffer.getvalue(), content_type="application/pdf")


class PromotionTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.product = Product.objects.create(
            name="2x2 ID Picture",
            category="ID photos",
            price=3000,
            unit_label="piece",
            default_spec={"media_size": "ps_a4", "copies": 1},
        )
        cls.other_product = Product.objects.create(
            name="Photo Print", category="Photos", price=1500,
        )
        cls.customer = User.objects.create(
            username="customer@example.com",
            email="customer@example.com",
            role=User.Role.CLIENT,
            email_verified=True,
        )
        cls.admin = User.objects.create(
            username="admin@example.com",
            email="admin@example.com",
            role=User.Role.ADMIN,
            email_verified=True,
        )

    def promotion(self, **overrides):
        values = {
            "name": "Ten percent off",
            "benefit_type": Promotion.BenefitType.PERCENTAGE,
            "value": 10,
            "status": Promotion.Status.ACTIVE,
        }
        values.update(overrides)
        return Promotion.objects.create(**values)

    def order(self, *, promotion=None, email="guest@example.com", user=None, product=None):
        product = product or self.product
        return Order.objects.create(
            user=user,
            status=Order.Status.DRAFT,
            processing_status="ready",
            guest_name="" if user else "Guest Customer",
            guest_contact_method="" if user else Order.ContactMethod.EMAIL,
            guest_contact_value="" if user else email,
            catalogue_product=product,
            product_name_snapshot=product.name,
            product_unit_price_snapshot=product.price,
            product_unit_label_snapshot=product.unit_label,
            product_min_quantity_snapshot=product.min_quantity,
            product_max_quantity_snapshot=product.max_quantity,
            product_quantity=1,
            promotion_request=promotion,
        )


class PromotionEvaluationTests(PromotionTestCase):
    def test_percentage_rounding_and_discount_clamping(self):
        promotion = self.promotion(value=10)
        evaluation = evaluate_promotion(
            identifier=promotion.slug,
            gross_subtotal=10001,
            product=self.product,
            product_quantity=1,
        )
        self.assertEqual(evaluation.discount_amount, 1000)
        self.assertEqual(evaluation.budget_hold, 1000)

        fixed = self.promotion(
            name="Fifty pesos off",
            benefit_type=Promotion.BenefitType.FIXED_AMOUNT,
            value=5000,
        )
        evaluation = evaluate_promotion(
            identifier=fixed.slug,
            gross_subtotal=3000,
            product=self.product,
            product_quantity=1,
        )
        self.assertEqual(evaluation.discount_amount, 3000)

    def test_free_product_uses_featured_unit_price_and_quantity(self):
        promotion = self.promotion(
            name="Free ID picture",
            benefit_type=Promotion.BenefitType.FREE_PRODUCT,
            value=0,
            free_product=self.product,
            free_quantity=2,
        )
        evaluation = evaluate_promotion(
            identifier=promotion.slug,
            gross_subtotal=6000,
            product=self.product,
            product_quantity=2,
        )
        self.assertEqual(evaluation.discount_amount, 6000)

    def test_inactive_scheduled_and_wrong_product_offers_are_rejected(self):
        cases = [
            (self.promotion(status=Promotion.Status.PAUSED), self.product, "promotion_inactive"),
            (
                self.promotion(
                    name="Future offer",
                    starts_at=timezone.now() + timedelta(days=1),
                ),
                self.product,
                "promotion_inactive",
            ),
            (
                self.promotion(name="Photos only", eligible_product=self.other_product),
                self.product,
                "product_not_eligible",
            ),
            (
                self.promotion(name="Minimum spend", min_spend=5000),
                self.product,
                "minimum_spend",
            ),
            (
                self.promotion(name="Minimum quantity", min_quantity=2),
                self.product,
                "quantity_not_eligible",
            ),
        ]
        for promotion, product, code in cases:
            with self.subTest(promotion=promotion.name):
                with self.assertRaises(PromotionError) as raised:
                    evaluate_promotion(
                        identifier=promotion.slug,
                        gross_subtotal=3000,
                        product=product,
                        product_quantity=1,
                    )
                self.assertEqual(raised.exception.code, code)

    def test_verification_and_code_requirements_are_enforced(self):
        verified = self.promotion(name="Verified customers", requires_email_verified=True)
        with self.assertRaises(PromotionError) as raised:
            evaluate_promotion(
                identifier=verified.slug,
                user=User(email="new@example.com"),
                gross_subtotal=3000,
                product=self.product,
                product_quantity=1,
            )
        self.assertEqual(raised.exception.code, "verification_required")

        coded = self.promotion(name="Code only", requires_code=True)
        with self.assertRaises(PromotionError) as raised:
            evaluate_promotion(
                identifier=coded.slug,
                gross_subtotal=3000,
                product=self.product,
                product_quantity=1,
            )
        self.assertEqual(raised.exception.code, "code_required")

        code = PromotionCode.objects.create(promotion=coded, code="facebook")
        evaluation = evaluate_promotion(
            identifier=coded.slug,
            code=code.code,
            gross_subtotal=3000,
            product=self.product,
            product_quantity=1,
        )
        self.assertEqual(evaluation.discount_amount, 300)
        code.is_active = False
        code.save(update_fields=["is_active"])
        with self.assertRaises(PromotionError) as raised:
            evaluate_promotion(
                identifier=coded.slug,
                code=code.code,
                gross_subtotal=3000,
                product=self.product,
                product_quantity=1,
            )
        self.assertEqual(raised.exception.code, "invalid_code")


class PromotionRedemptionTests(PromotionTestCase):
    def test_total_per_customer_and_code_limits(self):
        total = self.promotion(name="One redemption", total_redemption_limit=1)
        first = self.order(promotion=total, email="one@example.com")
        reserve_order_promotion(first, gross_subtotal=3000)
        with self.assertRaises(PromotionError) as raised:
            reserve_order_promotion(
                self.order(promotion=total, email="two@example.com"),
                gross_subtotal=3000,
            )
        self.assertEqual(raised.exception.code, "promotion_exhausted")

        per_customer = self.promotion(name="Once per customer", per_customer_limit=1)
        reserve_order_promotion(
            self.order(promotion=per_customer, email="same@example.com"),
            gross_subtotal=3000,
        )
        self.assertEqual(
            PromotionRedemption.objects.get(promotion=per_customer).customer_email,
            "same@example.com",
        )
        second_customer_order = self.order(promotion=per_customer, email="SAME@example.com")
        self.assertEqual(per_customer.per_customer_limit, 1)
        self.assertFalse(PromotionRedemption.objects.filter(order=second_customer_order).exists())
        active = per_customer.redemptions.filter(status__in=["reserved", "redeemed"]).exclude(order=second_customer_order)
        self.assertEqual(active.count(), 1)
        self.assertEqual(active.filter(customer_email__iexact="same@example.com").count(), 1)
        with self.assertRaises(PromotionError) as raised:
            reserve_order_promotion(
                second_customer_order,
                gross_subtotal=3000,
            )
        self.assertEqual(raised.exception.code, "already_redeemed")

        coded = self.promotion(name="Limited code", requires_code=True)
        code = PromotionCode.objects.create(promotion=coded, code="ONCE", max_redemptions=1)
        coded_order = self.order(promotion=coded, email="code@example.com")
        coded_order.promotion_code_input = code.code
        coded_order.save(update_fields=["promotion_code_input"])
        reserve_order_promotion(coded_order, gross_subtotal=3000)
        second = self.order(promotion=coded, email="other@example.com")
        second.promotion_code_input = code.code
        second.save(update_fields=["promotion_code_input"])
        with self.assertRaises(PromotionError) as raised:
            reserve_order_promotion(second, gross_subtotal=3000)
        self.assertEqual(raised.exception.code, "code_exhausted")

    def test_budget_is_reserved_and_released(self):
        promotion = self.promotion(name="Budgeted", value=50, budget_amount=1500)
        order = self.order(promotion=promotion)
        redemption = reserve_order_promotion(order, gross_subtotal=3000)
        self.assertEqual(redemption.reserved_budget_amount, 1500)
        self.assertEqual(promotion.budget_used, 1500)

        small_budget = self.promotion(name="Small budget", value=50, budget_amount=1000)
        with self.assertRaises(PromotionError) as raised:
            reserve_order_promotion(
                self.order(promotion=small_budget),
                gross_subtotal=3000,
            )
        self.assertEqual(raised.exception.code, "budget_exhausted")

        release_order_promotion(order, reason="Customer cancelled")
        redemption.refresh_from_db()
        promotion.refresh_from_db()
        self.assertEqual(redemption.status, PromotionRedemption.Status.RELEASED)
        self.assertEqual(promotion.budget_used, 0)
        self.assertTrue(PromotionEvent.objects.filter(
            promotion=promotion,
            event_type=PromotionEvent.EventType.RELEASED,
        ).exists())

    def test_reservation_is_idempotent_and_snapshotted(self):
        promotion = self.promotion(name="Snapshot offer", value=20)
        order = self.order(promotion=promotion)
        first = reserve_order_promotion(order, gross_subtotal=3000)
        second = reserve_order_promotion(order, gross_subtotal=3000)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(PromotionRedemption.objects.filter(order=order).count(), 1)
        snapshot = OrderPromotion.objects.get(order=order)
        self.assertEqual(snapshot.discount_amount, 600)
        self.assertEqual(snapshot.name_snapshot, "Snapshot offer")

    def test_finalization_uses_reserved_code_even_after_deactivation(self):
        promotion = self.promotion(
            name="Async offer",
            value=25,
            requires_code=True,
            budget_amount=1000,
        )
        code = PromotionCode.objects.create(promotion=promotion, code="ASYNC")
        order = self.order(promotion=promotion)
        order.promotion_code_input = code.code
        order.save(update_fields=["promotion_code_input"])
        reserve_order_promotion(order)
        code.is_active = False
        code.save(update_fields=["is_active"])

        redemption = finalize_order_promotion(order, gross_subtotal=3000)
        self.assertEqual(redemption.discount_amount, 750)
        self.assertEqual(redemption.reserved_budget_amount, 1000)
        self.assertEqual(redemption.code, code)

    def test_redeemed_and_cancelled_states_update_events_and_budget(self):
        promotion = self.promotion(name="Lifecycle offer", value=50)
        order = self.order(promotion=promotion)
        reserve_order_promotion(order, gross_subtotal=3000)
        transition_order(order, Order.Status.AWAITING_PAYMENT)
        redemption = PromotionRedemption.objects.get(order=order)
        self.assertEqual(redemption.status, PromotionRedemption.Status.REDEEMED)
        self.assertIsNotNone(redemption.redeemed_at)
        self.assertTrue(PromotionEvent.objects.filter(
            promotion=promotion,
            event_type=PromotionEvent.EventType.REDEEMED,
        ).exists())

        transition_order(order, Order.Status.CANCELLED)
        redemption.refresh_from_db()
        promotion.refresh_from_db()
        self.assertEqual(redemption.status, PromotionRedemption.Status.RELEASED)
        self.assertEqual(promotion.budget_used, 0)

    def test_released_reservations_cannot_be_reused(self):
        promotion = self.promotion()
        order = self.order(promotion=promotion)
        reserve_order_promotion(order, gross_subtotal=3000)
        release_order_promotion(order, reason="Processing failed")
        with self.assertRaises(PromotionError) as raised:
            reserve_order_promotion(order, gross_subtotal=3000)
        self.assertEqual(raised.exception.code, "redemption_released")


class PromotionPricingTests(PromotionTestCase):
    def test_repricing_preserves_historical_discount_snapshot(self):
        promotion = self.promotion(name="Historical discount", value=20)
        order = self.order(promotion=promotion)
        reserve_order_promotion(order, gross_subtotal=3000)
        reprice_order(order)
        self.assertEqual((order.gross_subtotal, order.discount_total, order.subtotal), (3000, 600, 2400))

        promotion.status = Promotion.Status.PAUSED
        promotion.save(update_fields=["status"])
        self.product.price = 9000
        self.product.save(update_fields=["price"])
        reprice_order(order)

        self.assertEqual(order.gross_subtotal, 3000)
        self.assertEqual(order.discount_total, 600)
        self.assertEqual(order.subtotal, 2400)
        self.assertEqual(order.quote_breakdown[-1]["kind"], "promotion")
        self.assertEqual(order.quote_breakdown[-1]["amount"], -600)

    def test_financial_adjustment_keeps_gross_and_discount_consistent(self):
        promotion = self.promotion(name="Adjustable", value=500, benefit_type=Promotion.BenefitType.FIXED_AMOUNT)
        order = self.order(promotion=promotion)
        reserve_order_promotion(order, gross_subtotal=3000)
        reprice_order(order)
        order.pricing_locked_at = timezone.now()
        order.save(update_fields=["pricing_locked_at"])

        adjustment = adjust_order_price(
            order,
            delta=1000,
            reason="Additional layout work",
            actor=self.admin,
        )
        order.refresh_from_db()
        self.assertEqual(adjustment.old_subtotal, 2500)
        self.assertEqual(adjustment.new_subtotal, 3500)
        self.assertEqual(order.gross_subtotal, 4000)
        self.assertEqual(order.discount_total, 500)
        self.assertEqual(order.subtotal, 3500)


class PromotionAPITests(PromotionTestCase):
    def setUp(self):
        self.api = APIClient()

    def test_public_quote_reports_gross_discount_and_zero_total(self):
        promotion = self.promotion(name="Free offer", value=100)
        response = self.api.post("/api/orders/quote/", {
            "order_mode": "catalogue",
            "product_id": self.product.pk,
            "product_quantity": 1,
            "promotion": promotion.slug,
        }, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["gross_subtotal"], 3000)
        self.assertEqual(body["discount_total"], 3000)
        self.assertEqual(body["subtotal"], 0)
        self.assertEqual(body["applied_promotions"][0]["slug"], promotion.slug)
        self.assertEqual(body["lines"][-1]["kind"], "promotion")
        self.assertEqual(body["lines"][-1]["amount"], -3000)

    def test_invalid_quote_promotion_returns_conflict_code(self):
        response = self.api.post("/api/orders/quote/", {
            "order_mode": "catalogue",
            "product_id": self.product.pk,
            "product_quantity": 1,
            "promotion": "missing-offer",
        }, format="json")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["code"], "promotion_not_found")

    @override_settings(ASYNC_FILE_PROCESSING_ENABLED=False, EMAIL_NOTIFICATIONS_ENABLED=False)
    def test_free_catalogue_order_skips_payment_and_marks_redemption_redeemed(self):
        promotion = self.promotion(
            name="Free catalogue product",
            benefit_type=Promotion.BenefitType.FREE_PRODUCT,
            value=0,
            free_product=self.product,
        )

        response = self.api.post("/api/orders/", {
            "order_mode": "catalogue",
            "product_id": self.product.pk,
            "product_quantity": 1,
            "promotion": promotion.slug,
            "files": [pdf_upload()],
            "guest_name": "Guest Customer",
            "guest_contact_method": "email",
            "guest_contact_value": "guest@example.com",
            "spec": json.dumps({"media_size": "ps_a4", "copies": 1}),
            "utm_source": "facebook",
            "utm_campaign": "launch",
        }, format="multipart")
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        order = Order.objects.get(pk=body["order"]["id"])
        self.assertEqual(order.status, Order.Status.PENDING_REVIEW)
        self.assertEqual((order.gross_subtotal, order.discount_total, order.subtotal), (3000, 3000, 0))
        self.assertTrue(order.is_paid_in_full)
        self.assertEqual(Payment.objects.filter(order=order).count(), 0)
        redemption = PromotionRedemption.objects.get(order=order)
        self.assertEqual(redemption.status, PromotionRedemption.Status.REDEEMED)
        self.assertTrue(PromotionEvent.objects.filter(
            promotion=promotion,
            order=order,
            event_type=PromotionEvent.EventType.ORDER,
            utm_source="facebook",
        ).exists())

        with patch("apps.payments.paymongo.PayMongoClient.create_payment_intent") as provider:
            checkout = self.api.post("/api/payments/checkout/", {
                "order_id": order.pk,
                "payment_type": Order.PaymentType.FULL,
            }, format="json")
        self.assertEqual(checkout.status_code, 409)
        self.assertEqual(checkout.json()["code"], "order_not_payable")
        provider.assert_not_called()

    def test_active_listing_event_tracking_and_crawler_landing_page(self):
        draft = self.promotion(name="Draft", status=Promotion.Status.DRAFT)
        self.assertEqual(self.api.get(f"/api/promotions/{draft.slug}/").status_code, 404)
        self.assertEqual(self.api.post(f"/api/promotions/{draft.slug}/events/", {}, format="json").status_code, 404)
        self.assertEqual(self.api.get(f"/offers/{draft.slug}/").status_code, 404)

        promotion = self.promotion(
            name="Facebook launch",
            landing_title="Get a free ID picture",
            landing_message="Limited time offer",
            is_featured=True,
        )
        active = self.api.get("/api/promotions/active/")
        self.assertEqual([item["slug"] for item in active.json()], [promotion.slug])
        event = self.api.post(f"/api/promotions/{promotion.slug}/events/", {
            "utm": {"utm_source": "facebook", "utm_campaign": "launch"},
        }, format="json")
        self.assertEqual(event.status_code, 201)
        self.assertTrue(PromotionEvent.objects.filter(
            promotion=promotion,
            event_type=PromotionEvent.EventType.VIEW,
            utm_source="facebook",
        ).exists())

        landing = self.api.get(f"/offers/{promotion.slug}/")
        self.assertEqual(landing.status_code, 200)
        self.assertContains(landing, 'property="og:title"')
        self.assertContains(landing, "Get a free ID picture")
        self.assertContains(landing, f"promotion={promotion.slug}")

    def test_admin_management_is_owner_only_and_retains_history(self):
        self.assertIn(self.api.get("/api/admin/promotions/").status_code, (401, 403))
        customer_client = APIClient()
        customer_client.force_authenticate(user=self.customer)
        self.assertEqual(customer_client.get("/api/admin/promotions/").status_code, 403)
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.admin)

        created = admin_client.post("/api/admin/promotions/", {
            "name": "Admin campaign",
            "benefit_type": "fixed_amount",
            "value": 500,
            "status": "active",
        }, format="json")
        self.assertEqual(created.status_code, 201, created.content)
        promotion = Promotion.objects.get(pk=created.json()["id"])
        order = self.order(promotion=promotion)
        reserve_order_promotion(order, gross_subtotal=3000)

        deleted = admin_client.delete(f"/api/admin/promotions/{promotion.pk}/")
        self.assertEqual(deleted.status_code, 409)
        self.assertTrue(Promotion.objects.filter(pk=promotion.pk).exists())
        redemptions = admin_client.get("/api/admin/promotions/redemptions/", {"promotion": promotion.pk})
        self.assertEqual(redemptions.status_code, 200)
        self.assertEqual(redemptions.json()[0]["order_tracking_id"], order.tracking_id)


class PromotionCriteriaTests(PromotionTestCase):
    """Admin and public surfaces for promotion-level validation criteria."""

    def setUp(self):
        self.admin_client = APIClient()
        self.admin_client.force_authenticate(user=self.admin)
        self.anon = APIClient()

    def test_model_full_clean_enforces_the_schema(self):
        promotion = self.promotion(validation_criteria=[{"type": "required_file_type", "accept": []}])
        with self.assertRaises(Exception):
            promotion.full_clean()

    def test_admin_patch_round_trip(self):
        promotion = self.promotion()
        rules = [{"type": "minimum_files", "value": 2}]
        response = self.admin_client.patch(
            f"/api/admin/promotions/{promotion.pk}/",
            {**{field: getattr(promotion, field) for field in (
                "name", "benefit_type", "value", "status",
            )}, "validation_criteria": rules},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        promotion.refresh_from_db()
        self.assertEqual(promotion.validation_criteria, rules)

    def test_admin_patch_rejects_invalid_rules(self):
        promotion = self.promotion()
        response = self.admin_client.patch(
            f"/api/admin/promotions/{promotion.pk}/",
            {"validation_criteria": [{"type": "required_fields", "fields": ["password"]}]},
            format="json",
        )
        self.assertEqual(response.status_code, 400, response.content)
        promotion.refresh_from_db()
        self.assertEqual(promotion.validation_criteria, [])

    def test_criteria_subresource_get_put_clear(self):
        promotion = self.promotion()
        url = f"/api/admin/promotions/{promotion.pk}/criteria/"
        self.assertEqual(self.admin_client.get(url).json(), {"validation_criteria": []})
        rules = [{"type": "max", "value": 1}]
        bad = self.admin_client.put(url, {"validation_criteria": rules}, format="json")
        self.assertEqual(bad.status_code, 400)
        rules = [{"type": "maximum_file_size", "bytes": 5_000_000}]
        ok = self.admin_client.put(url, {"validation_criteria": rules}, format="json")
        self.assertEqual(ok.status_code, 200, ok.content)
        self.assertEqual(ok.json(), {"validation_criteria": rules})
        cleared = self.admin_client.put(url, {"validation_criteria": []}, format="json")
        self.assertEqual(cleared.json(), {"validation_criteria": []})
        promotion.refresh_from_db()
        self.assertEqual(promotion.validation_criteria, [])

    def test_criteria_subresource_requires_admin(self):
        promotion = self.promotion()
        url = f"/api/admin/promotions/{promotion.pk}/criteria/"
        self.assertIn(self.anon.get(url).status_code, (401, 403))
        self.assertIn(
            self.anon.put(url, {"validation_criteria": []}, format="json").status_code, (401, 403),
        )

    def test_public_payload_exposes_criteria_hints_source(self):
        promotion = self.promotion(validation_criteria=[
            {"type": "required_file_type", "accept": ["image/jpeg"]},
        ])
        response = self.anon.get("/api/promotions/active/")
        self.assertEqual(response.status_code, 200)
        row = next(item for item in response.json() if item["id"] == promotion.pk)
        self.assertEqual(row["validation_criteria"], promotion.validation_criteria)

