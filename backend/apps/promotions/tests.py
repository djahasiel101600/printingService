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
    b1t1_free_unit_allowance,
    evaluate_promotion,
    finalize_order_promotion,
    mark_order_promotion_redeemed,
    promotion_line,
    release_order_promotion,
    reserve_order_promotion,
    resolve_b1t1_delivered_quantity,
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
        self.assertEqual(row["benefit_type"], promotion.benefit_type)
        self.assertEqual(row["b1t1_quantity_threshold"], promotion.b1t1_quantity_threshold)


class Buy1Take1Tests(PromotionTestCase):
    """Buy N Take N: bought pieces earn the same number free ones.

    The views convert the quantity a customer types into the pieces the shop
    produces, so everything below the view layer only ever sees the delivered
    basket: half of it is bought, half is the gift.
    """

    def setUp(self):
        self.api = APIClient()
        self.admin_client = APIClient()
        self.admin_client.force_authenticate(user=self.admin)

    def b1t1(self, **overrides):
        values = {
            "name": "Buy 1 Take 1 ID pictures",
            "benefit_type": Promotion.BenefitType.BUY1TAKE1,
            "value": 0,
            "status": Promotion.Status.ACTIVE,
            "eligible_product": self.product,
        }
        values.update(overrides)
        return self.promotion(**values)

    def quantity_order(self, promotion, quantity, paid=None, *, user=None):
        """An order holding a delivered basket of ``quantity``, bought ``paid`` pieces.

        ``paid`` is left null by default so a test can reproduce the historical
        shape, where only the finished basket was stored and half of it is the gift.
        """
        order = self.order(promotion=promotion, user=user or self.customer)
        order.product_quantity = quantity
        order.product_paid_quantity = paid
        order.save(update_fields=["product_quantity", "product_paid_quantity"])
        return order

    def reserved(self, promotion, paid, *, user=None):
        """Reserve ``promotion`` for an order that bought ``paid`` pieces.

        Walks the same path the views do: grow the basket to the delivered count,
        store both numbers, then let the reservation price it and record the pieces
        it handed away. Returns the order alongside its redemption row.
        """
        user = user or self.customer
        delivered = resolve_b1t1_delivered_quantity(
            identifier=promotion.slug,
            product=self.product,
            paid_quantity=paid,
            user=user,
        )
        order = self.quantity_order(promotion, delivered, paid, user=user)
        redemption = reserve_order_promotion(order, gross_subtotal=delivered * self.product.price)
        return order, redemption

    # -- the free-unit rule ----------------------------------------------------

    def test_bought_pieces_earn_an_equal_number_free(self):
        promotion = self.b1t1()
        self.assertEqual(
            [promotion.b1t1_earned_free_units(quantity) for quantity in (0, 1, 2, 3, 4, 5, 9, 10)],
            [0, 1, 2, 3, 4, 5, 9, 10],
        )
        self.assertEqual(
            [promotion.b1t1_delivered_quantity(quantity) for quantity in (1, 2, 4)],
            [2, 4, 8],
        )
        buy_two = self.b1t1(name="Buy 2 Take 2", b1t1_quantity_threshold=2)
        self.assertEqual(
            [buy_two.b1t1_earned_free_units(quantity) for quantity in (1, 2, 3, 5)],
            [0, 2, 2, 4],
        )
        # Only whole blocks of bought pieces count, and a partial one earns nothing.
        self.assertEqual(buy_two.b1t1_delivered_quantity(1), 1)
        # Only Buy 1 Take 1 offers hand pieces out this way.
        self.assertEqual(self.promotion().b1t1_earned_free_units(10), 0)
        self.assertEqual(self.promotion().b1t1_delivered_quantity(10), 10)

    def test_delivered_quantity_respects_the_product_maximum(self):
        promotion = self.b1t1()
        # Two bought would normally become four produced, but the product caps at three.
        self.assertEqual(promotion.b1t1_delivered_quantity(2, max_quantity=3), 3)
        # A product that cannot hold the gift keeps the ordered quantity untouched.
        self.assertEqual(promotion.b1t1_delivered_quantity(4, max_quantity=4), 4)
        self.assertEqual(promotion.b1t1_delivered_quantity(4, max_quantity=None), 8)
        self.assertEqual(promotion.b1t1_delivered_quantity(4, max_quantity=1), 4)

    def test_free_units_count_complete_blocks_only(self):
        promotion = self.b1t1()
        self.assertEqual(
            [promotion.b1t1_free_units(quantity) for quantity in (0, 1, 2, 3, 4, 5, 9, 10)],
            [0, 0, 1, 1, 2, 2, 4, 5],
        )
        buy_two = self.b1t1(name="Buy 2 Take 2", b1t1_quantity_threshold=2)
        self.assertEqual(
            [buy_two.b1t1_free_units(quantity) for quantity in (3, 4, 5, 7, 8, 9)],
            [0, 2, 2, 2, 4, 4],
        )
        # Only Buy 1 Take 1 offers hand pieces out this way.
        self.assertEqual(self.promotion().b1t1_free_units(10), 0)

    def test_every_earned_block_prices_as_a_free_half(self):
        # The delivered basket always hands back exactly what the buyer earned,
        # which is what keeps repricing and historical quotes stable.
        for threshold in (1, 2, 3):
            promotion = self.b1t1(
                name=f"Buy {threshold} Take {threshold}", b1t1_quantity_threshold=threshold,
            )
            for paid in range(1, 13):
                delivered = promotion.b1t1_delivered_quantity(paid)
                with self.subTest(threshold=threshold, paid=paid):
                    self.assertEqual(promotion.b1t1_free_units(delivered), promotion.b1t1_earned_free_units(paid))

    def test_allowance_bounds_the_gift_whatever_the_quantity(self):
        # The piece budget stands on its own: one piece left means one piece given,
        # whether the customer bought one or ten.
        promotion = self.b1t1()
        self.assertEqual(
            [promotion.b1t1_bonus_units(paid, allowance=1) for paid in (1, 2, 5, 10)],
            [1, 1, 1, 1],
        )
        self.assertEqual(
            [promotion.b1t1_delivered_quantity(paid, allowance=1) for paid in (1, 2, 5, 10)],
            [2, 3, 6, 11],
        )
        # A budget large enough for the blocks stops at the blocks, and an empty one
        # leaves the ordered quantity untouched.
        self.assertEqual(promotion.b1t1_bonus_units(3, allowance=9), 3)
        self.assertEqual(promotion.b1t1_delivered_quantity(3, allowance=0), 3)
        # No budget at all means the offer is uncapped.
        self.assertEqual(promotion.b1t1_bonus_units(5, allowance=None), 5)
        # The product's own ceiling still outranks a generous budget, and it can never
        # take back a piece the customer paid for.
        self.assertEqual(promotion.b1t1_bonus_units(4, max_quantity=6, allowance=9), 2)
        self.assertEqual(promotion.b1t1_delivered_quantity(4, max_quantity=4, allowance=9), 4)
        # A partial budget can leave the basket off a whole block, which is exactly the
        # case the delivered-basket shorthand cannot express.
        buy_two = self.b1t1(name="Buy 2 Take 2", b1t1_quantity_threshold=2)
        self.assertEqual(buy_two.b1t1_bonus_units(5, allowance=3), 3)
        self.assertEqual(buy_two.b1t1_delivered_quantity(5, allowance=3), 8)
        self.assertNotEqual(buy_two.b1t1_free_units(8), 3)

    # -- pricing ---------------------------------------------------------------

    def test_happy_path_subtracts_the_free_pieces(self):
        promotion = self.b1t1()
        evaluation = evaluate_promotion(
            identifier=promotion.slug,
            gross_subtotal=12000,
            product=self.product,
            product_quantity=4,
        )
        self.assertEqual((evaluation.discount_amount, evaluation.budget_hold), (6000, 6000))
        payload = evaluation.as_dict()
        self.assertEqual(payload["benefit_type"], "buy1take1")
        self.assertEqual(payload["free_units"], 2)
        self.assertEqual(payload["b1t1_quantity_threshold"], 1)
        line = promotion_line(evaluation)
        self.assertEqual(line["kind"], "buy1take1")
        self.assertEqual(line["label"], "Buy 1 Take 1 — 2 free")
        self.assertEqual(line["amount"], -6000)

    def test_threshold_not_met_and_missing_product_are_rejected(self):
        promotion = self.b1t1()
        with self.assertRaises(PromotionError) as raised:
            evaluate_promotion(
                identifier=promotion.slug, gross_subtotal=3000,
                product=self.product, product_quantity=1,
            )
        self.assertEqual(raised.exception.code, "quantity_not_eligible")
        self.assertIn("Buy 1 to get 1 free", raised.exception.detail)
        self.assertIn("add 1 more piece", raised.exception.detail)

        buy_two = self.b1t1(name="Buy 2 Take 2", b1t1_quantity_threshold=2)
        with self.assertRaises(PromotionError) as raised:
            evaluate_promotion(
                identifier=buy_two.slug, gross_subtotal=9000,
                product=self.product, product_quantity=3,
            )
        self.assertEqual(raised.exception.code, "quantity_not_eligible")
        self.assertIn("Buy 2 to get 2 free", raised.exception.detail)
        self.assertIn("add 1 more piece", raised.exception.detail)

        unpriced = self.b1t1(name="Bulk buy", eligible_product=None)
        with self.assertRaises(PromotionError) as raised:
            evaluate_promotion(identifier=unpriced.slug, gross_subtotal=5000, product_quantity=4)
        self.assertEqual(raised.exception.code, "product_not_eligible")

    def test_alternative_target_product_prices_the_gift(self):
        # Uncapped so the block maths is what is under test, not the piece budget.
        promotion = self.b1t1(free_product=self.other_product, per_customer_limit=0)
        evaluation = evaluate_promotion(
            identifier=promotion.slug, gross_subtotal=12000, product=self.product, product_quantity=4,
        )
        self.assertEqual(evaluation.discount_amount, 3000)

    def test_existing_rules_still_gate_the_offer(self):
        cases = [
            ({"min_quantity": 6}, 4, 12000, "quantity_not_eligible"),
            ({"min_spend": 20000}, 4, 12000, "minimum_spend"),
            ({"eligible_product": None, "eligible_category": "Photos"}, 4, 12000, "product_not_eligible"),
            ({"budget_amount": 2000}, 4, 12000, "budget_exhausted"),
        ]
        for overrides, quantity, gross, code in cases:
            with self.subTest(**overrides):
                promotion = self.b1t1(name=f"Gated {code}", **overrides)
                with self.assertRaises(PromotionError) as raised:
                    evaluate_promotion(
                        identifier=promotion.slug, gross_subtotal=gross,
                        product=self.product, product_quantity=quantity,
                    )
                self.assertEqual(raised.exception.code, code)

        # A budget that covers the blocks is spent exactly.
        promotion = self.b1t1(name="Budgeted buy", budget_amount=6000)
        evaluation = evaluate_promotion(
            identifier=promotion.slug, gross_subtotal=12000, product=self.product, product_quantity=4,
        )
        self.assertEqual(evaluation.discount_amount, 6000)
        self.assertEqual(evaluation.budget_hold, 6000)

    def test_discount_is_clamped_to_the_gross_subtotal(self):
        promotion = self.b1t1()
        evaluation = evaluate_promotion(
            identifier=promotion.slug, gross_subtotal=4000, product=self.product, product_quantity=4,
        )
        self.assertEqual(evaluation.discount_amount, 4000)

    def test_other_benefit_types_keep_the_generic_promotion_line(self):
        cases = [
            {"value": 10},
            {"benefit_type": Promotion.BenefitType.FIXED_AMOUNT, "value": 500},
            {
                "benefit_type": Promotion.BenefitType.FREE_PRODUCT, "value": 0,
                "free_product": self.product, "free_quantity": 1,
            },
        ]
        for index, overrides in enumerate(cases):
            promotion = self.promotion(name=f"Unchanged offer {index}", **overrides)
            evaluation = evaluate_promotion(
                identifier=promotion.slug, gross_subtotal=3000, product=self.product, product_quantity=1,
            )
            line = promotion_line(evaluation)
            self.assertEqual(line["kind"], "promotion")
            self.assertEqual(line["label"], f"Promotion: {promotion.name}")

    # -- reservation and historical quotes --------------------------------------

    def test_reserved_order_reports_the_buy1take1_line_after_repricing(self):
        promotion = self.b1t1()
        order = self.quantity_order(promotion, 4)
        reserve_order_promotion(order, gross_subtotal=12000)
        reprice_order(order)
        self.assertEqual((order.gross_subtotal, order.discount_total, order.subtotal), (12000, 6000, 6000))

        snapshot = OrderPromotion.objects.get(order=order)
        self.assertEqual(snapshot.benefit_type_snapshot, "buy1take1")
        self.assertEqual(snapshot.snapshot["b1t1_quantity_threshold"], 1)
        self.assertEqual(snapshot.snapshot["b1t1_free_units"], 2)

        line = order.quote_breakdown[-1]
        self.assertEqual(line["kind"], "buy1take1")
        self.assertEqual(line["label"], "Buy 1 Take 1 — 2 free")
        self.assertEqual(line["amount"], -6000)

        # The threshold survives later edits to the promotion itself.
        promotion.b1t1_quantity_threshold = 3
        promotion.save(update_fields=["b1t1_quantity_threshold"])
        reprice_order(order)
        self.assertEqual(order.quote_breakdown[-1]["label"], "Buy 1 Take 1 — 2 free")

    # -- per-customer free-piece budget -----------------------------------------

    def test_a_single_order_cannot_take_more_pieces_than_the_limit(self):
        # The reported bug: on a "1 per customer" offer a quantity of five printed ten
        # pieces and discounted five of them, so one order spent five claims' worth.
        promotion = self.b1t1()
        for paid in (2, 3, 5):
            with self.subTest(paid=paid):
                evaluation = evaluate_promotion(
                    identifier=promotion.slug,
                    gross_subtotal=(paid + 1) * self.product.price,
                    product=self.product,
                    product_quantity=paid + 1,
                    paid_quantity=paid,
                )
                self.assertEqual(evaluation.snapshot["b1t1_free_units"], 1)
                self.assertEqual(evaluation.as_dict()["free_units"], 1)
                self.assertEqual(evaluation.discount_amount, self.product.price)
                self.assertEqual(
                    promotion_line(evaluation)["label"], "Buy 1 Take 1 — 1 free",
                )

    def test_the_piece_budget_is_spent_across_orders_not_per_order(self):
        # Two claims are allowed, but only two free pieces in total: it is the piece
        # budget that runs out first, not the order count.
        promotion = self.b1t1(name="Two free pieces per customer", per_customer_limit=2)
        first_order, first = self.reserved(promotion, 4, user=self.customer)
        self.assertEqual(first_order.product_quantity, 6)
        self.assertEqual((first.discount_amount, first.free_units), (6000, 2))
        self.assertEqual(promotion.redemption_count, 1)
        self.assertEqual(b1t1_free_unit_allowance(promotion, user=self.customer), 0)

        with self.assertRaises(PromotionError) as raised:
            self.reserved(promotion, 2, user=self.customer)
        self.assertEqual(raised.exception.code, "already_redeemed")
        self.assertIn("free pieces", raised.exception.detail)

        # A different shopper is untouched by the first one's spending.
        other = User.objects.create(
            username="other@example.com", email="other@example.com", role=User.Role.CLIENT,
        )
        second_order, other_claim = self.reserved(promotion, 3, user=other)
        self.assertEqual((other_claim.free_units, second_order.product_quantity), (2, 5))

    def test_releasing_a_claim_returns_its_free_pieces(self):
        promotion = self.b1t1(name="Two free pieces per customer", per_customer_limit=2)
        first_order, first = self.reserved(promotion, 4, user=self.customer)
        self.assertEqual(first.free_units, 2)
        release_order_promotion(first_order, reason="Cancelled by the customer")
        # A released claim stops spending, so the very same pieces are available again.
        self.assertEqual(b1t1_free_unit_allowance(promotion, user=self.customer), 2)
        self.assertEqual(promotion.redemption_count, 0)
        second_order, second = self.reserved(promotion, 5, user=self.customer)
        self.assertEqual((second.free_units, second_order.product_quantity), (2, 7))

    def test_reservation_records_the_pieces_the_admin_report_shows(self):
        promotion = self.b1t1()
        order, redemption = self.reserved(promotion, 6, user=self.customer)
        self.assertEqual(
            (order.product_paid_quantity, order.product_quantity, order.product_bonus_quantity),
            (6, 7, 1),
        )
        self.assertEqual((redemption.free_units, redemption.discount_amount), (1, 3000))
        self.assertEqual(OrderPromotion.objects.get(order=order).snapshot["b1t1_free_units"], 1)

        rows = self.admin_client.get(
            "/api/admin/promotions/redemptions/", {"promotion": promotion.pk},
        ).json()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["free_units"], 1)
        self.assertEqual(rows[0]["order"], order.pk)
        # The claim count stays the number of orders that used the offer, and now
        # agrees with the single piece that order was allowed to take.
        self.assertEqual(promotion.redemption_count, 1)

    def test_alternate_target_gifts_draw_from_the_same_budget(self):
        # The budget counts gifted pieces whatever they are: a bigger quantity may not
        # turn a "1 per customer" offer into two free copies of another product.
        promotion = self.b1t1(name="Free photo print", free_product=self.other_product)
        evaluation = evaluate_promotion(
            identifier=promotion.slug, gross_subtotal=12000,
            product=self.product, product_quantity=4,
        )
        self.assertEqual(evaluation.snapshot["b1t1_free_units"], 1)
        self.assertEqual(evaluation.discount_amount, self.other_product.price)

        order = self.quantity_order(promotion, 4)
        reserve_order_promotion(order, gross_subtotal=12000)
        with self.assertRaises(PromotionError) as raised:
            evaluate_promotion(
                identifier=promotion.slug, gross_subtotal=12000,
                product=self.product, product_quantity=4, user=self.customer,
            )
        self.assertEqual(raised.exception.code, "already_redeemed")

    # -- API surfaces -----------------------------------------------------------

    def test_public_quote_exposes_the_buy1take1_line_and_applied_promotion(self):
        # Unlimited per customer, so the offer gives whole blocks: four bought become
        # eight printed. The piece budget is covered by its own tests below.
        promotion = self.b1t1(per_customer_limit=0)
        response = self.api.post("/api/orders/quote/", {
            "order_mode": "catalogue",
            "product_id": self.product.pk,
            "product_quantity": 4,
            "promotion": promotion.slug,
        }, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        # Four bought pieces become eight printed ones; the price stays at four.
        self.assertEqual((body["paid_quantity"], body["bonus_quantity"]), (4, 4))
        self.assertEqual(body["delivered_quantity"], 8)
        self.assertEqual(body["gross_subtotal"], 24000)
        self.assertEqual(body["discount_total"], 12000)
        self.assertEqual(body["subtotal"], 12000)
        self.assertEqual(body["lines"][0]["quantity"], 8)
        self.assertEqual(body["lines"][-1]["kind"], "buy1take1")
        self.assertEqual(body["lines"][-1]["label"], "Buy 1 Take 1 — 4 free")
        applied = body["applied_promotions"][0]
        self.assertEqual(applied["benefit_type"], "buy1take1")
        self.assertEqual(applied["free_units"], 4)
        self.assertEqual(applied["b1t1_quantity_threshold"], 1)

    def test_public_quote_gives_a_single_piece_order_its_free_partner(self):
        # The whole point of the offer: one piece typed in, two printed, one paid for.
        promotion = self.b1t1()
        response = self.api.post("/api/orders/quote/", {
            "order_mode": "catalogue",
            "product_id": self.product.pk,
            "product_quantity": 1,
            "promotion": promotion.slug,
        }, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual((body["gross_subtotal"], body["discount_total"], body["subtotal"]), (6000, 3000, 3000))
        self.assertEqual((body["paid_quantity"], body["bonus_quantity"], body["delivered_quantity"]), (1, 1, 2))
        self.assertEqual(body["lines"][-1]["label"], "Buy 1 Take 1 — 1 free")

        # Without the offer the same request quotes the plain single piece.
        plain = self.api.post("/api/orders/quote/", {
            "order_mode": "catalogue",
            "product_id": self.product.pk,
            "product_quantity": 1,
        }, format="json")
        self.assertEqual(plain.status_code, 200, plain.content)
        self.assertEqual(plain.json()["subtotal"], 3000)
        self.assertNotIn("bonus_quantity", plain.json())

    def test_public_quote_clamps_the_gift_to_the_product_maximum(self):
        self.product.max_quantity = 3
        self.product.save(update_fields=["max_quantity"])
        promotion = self.b1t1()
        response = self.api.post("/api/orders/quote/", {
            "order_mode": "catalogue",
            "product_id": self.product.pk,
            "product_quantity": 2,
            "promotion": promotion.slug,
        }, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        # Only one gifted piece fits under the cap, so three are printed for two paid.
        self.assertEqual((body["paid_quantity"], body["bonus_quantity"], body["delivered_quantity"]), (2, 1, 3))
        self.assertEqual((body["gross_subtotal"], body["discount_total"], body["subtotal"]), (9000, 3000, 6000))

    def test_public_quote_reports_a_bought_piece_shortfall_for_a_larger_block(self):
        promotion = self.b1t1(name="Buy 2 Take 2", b1t1_quantity_threshold=2)
        response = self.api.post("/api/orders/quote/", {
            "order_mode": "catalogue",
            "product_id": self.product.pk,
            "product_quantity": 1,
            "promotion": promotion.slug,
        }, format="json")
        self.assertEqual(response.status_code, 409, response.content)
        body = response.json()
        self.assertEqual(body["code"], "quantity_not_eligible")
        self.assertIn("Buy 2 to get 2 free", body["detail"])
        self.assertIn("add 1 more piece", body["detail"])

    def test_alternate_target_offer_leaves_the_ordered_quantity_alone(self):
        # A gift pointing at another product cannot ride inside this order's pieces,
        # so it keeps subtracting that product's price instead of inflating quantity.
        promotion = self.b1t1(free_product=self.other_product, per_customer_limit=0)
        response = self.api.post("/api/orders/quote/", {
            "order_mode": "catalogue",
            "product_id": self.product.pk,
            "product_quantity": 4,
            "promotion": promotion.slug,
        }, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertNotIn("bonus_quantity", body)
        self.assertEqual((body["gross_subtotal"], body["discount_total"], body["subtotal"]), (12000, 3000, 9000))
        self.assertEqual(body["lines"][0]["quantity"], 4)

    def test_public_quote_caps_the_gift_at_the_allowance(self):
        # The reproduction from the report: "1 per customer" and a quantity of two.
        promotion = self.b1t1()
        response = self.api.post("/api/orders/quote/", {
            "order_mode": "catalogue",
            "product_id": self.product.pk,
            "product_quantity": 2,
            "promotion": promotion.slug,
        }, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(
            (body["paid_quantity"], body["bonus_quantity"], body["delivered_quantity"]), (2, 1, 3),
        )
        self.assertEqual(body["lines"][0]["quantity"], 3)
        self.assertEqual(body["lines"][-1]["label"], "Buy 1 Take 1 — 1 free")
        self.assertEqual(body["applied_promotions"][0]["free_units"], 1)
        self.assertEqual((body["gross_subtotal"], body["discount_total"]), (9000, 3000))
        # Three pieces are printed but the customer is billed for the two they typed.
        self.assertEqual(body["subtotal"], 2 * self.product.price)

    @override_settings(ASYNC_FILE_PROCESSING_ENABLED=False, EMAIL_NOTIFICATIONS_ENABLED=False)
    def test_created_order_keeps_the_paid_count_and_refuses_the_next_claim(self):
        promotion = self.b1t1()
        self.api.force_authenticate(user=self.customer)

        def place_order(quantity):
            return self.api.post("/api/orders/", {
                "order_mode": "catalogue",
                "product_id": self.product.pk,
                "product_quantity": quantity,
                "promotion": promotion.slug,
                "files": [pdf_upload()],
                "spec": json.dumps({"media_size": "ps_a4", "copies": 1}),
            }, format="multipart")

        created = place_order(2)
        self.assertEqual(created.status_code, 201, created.content)
        order = Order.objects.get(pk=created.json()["order"]["id"])
        # The limit holds inside the order that had never seen the allowance spent.
        self.assertEqual(
            (order.product_paid_quantity, order.product_quantity, order.product_bonus_quantity),
            (2, 3, 1),
        )
        self.assertEqual((order.gross_subtotal, order.discount_total, order.subtotal), (9000, 3000, 6000))
        self.assertEqual(PromotionRedemption.objects.get(order=order).free_units, 1)
        self.assertEqual(promotion.redemption_count, 1)

        # The free piece is used up, so a second order cannot unlock another one.
        refused = place_order(4)
        self.assertEqual(refused.status_code, 409, refused.content)
        self.assertEqual(refused.json()["code"], "already_redeemed")

    def test_admin_serializer_round_trips_the_threshold(self):
        created = self.admin_client.post("/api/admin/promotions/", {
            "name": "Admin buy one",
            "benefit_type": "buy1take1",
            "value": 0,
            "status": "active",
            "b1t1_quantity_threshold": 2,
        }, format="json")
        self.assertEqual(created.status_code, 201, created.content)
        self.assertEqual(created.json()["b1t1_quantity_threshold"], 2)

        invalid = self.admin_client.post("/api/admin/promotions/", {
            "name": "Broken buy one",
            "benefit_type": "buy1take1",
            "value": 0,
            "status": "active",
            "b1t1_quantity_threshold": 0,
        }, format="json")
        self.assertEqual(invalid.status_code, 400, invalid.content)
        self.assertIn("b1t1_quantity_threshold", invalid.json())


class PromotionCodeAPITests(PromotionTestCase):
    """Admin CRUD surface for the codes a `requires_code` offer needs.

    The nested route hands the promotion id to the view as a URL keyword, so these
    tests walk the real path rather than the serializer: a name that stops matching
    the view's signature surfaces as a 500, not a validation error.
    """

    def setUp(self):
        self.admin_client = APIClient()
        self.admin_client.force_authenticate(user=self.admin)
        self.anon = APIClient()

    def test_admin_lists_and_creates_codes_on_a_promotion(self):
        promotion = self.promotion(name="Twenty percent off", value=20, requires_code=True)
        url = f"/api/admin/promotions/{promotion.pk}/codes/"
        self.assertEqual(self.admin_client.get(url).json(), [])

        created = self.admin_client.post(url, {
            "code": " welcome 20 ",
            "is_active": True,
            "max_redemptions": 50,
        }, format="json")
        self.assertEqual(created.status_code, 201, created.content)
        self.assertEqual(created.json()["code"], "WELCOME20")
        self.assertEqual(created.json()["max_redemptions"], 50)
        self.assertEqual(created.json()["redemption_count"], 0)
        self.assertEqual(PromotionCode.objects.get(promotion=promotion).code, "WELCOME20")
        self.assertEqual([row["code"] for row in self.admin_client.get(url).json()], ["WELCOME20"])

    def test_a_code_without_a_limit_stays_unlimited(self):
        promotion = self.promotion(name="No limit", requires_code=True)
        created = self.admin_client.post(
            f"/api/admin/promotions/{promotion.pk}/codes/", {"code": "OPEN"}, format="json",
        )
        self.assertEqual(created.status_code, 201, created.content)
        self.assertIsNone(created.json()["max_redemptions"])

    def test_duplicate_code_is_a_validation_error_not_a_server_error(self):
        first = self.promotion(name="First")
        second = self.promotion(name="Second", slug="second-offer")
        self.admin_client.post(f"/api/admin/promotions/{first.pk}/codes/", {"code": "TAKE10"}, format="json")

        clash = self.admin_client.post(
            f"/api/admin/promotions/{second.pk}/codes/", {"code": "TAKE10"}, format="json",
        )
        self.assertEqual(clash.status_code, 400, clash.content)
        self.assertIn("code", clash.json())
        self.assertEqual(PromotionCode.objects.filter(code="TAKE10").count(), 1)

    def test_blank_code_is_rejected(self):
        promotion = self.promotion(name="Blank")
        response = self.admin_client.post(
            f"/api/admin/promotions/{promotion.pk}/codes/", {"code": "   "}, format="json",
        )
        self.assertEqual(response.status_code, 400, response.content)

    def test_missing_promotion_is_not_found(self):
        url = "/api/admin/promotions/999999/codes/"
        self.assertEqual(self.admin_client.get(url).status_code, 404)
        self.assertEqual(
            self.admin_client.post(url, {"code": "ORPHAN"}, format="json").status_code, 404,
        )

    def test_code_endpoints_are_admin_only(self):
        promotion = self.promotion(name="Private codes", requires_code=True)
        url = f"/api/admin/promotions/{promotion.pk}/codes/"
        self.assertIn(self.anon.get(url).status_code, (401, 403))
        self.assertIn(self.anon.post(url, {"code": "SNEAK"}, format="json").status_code, (401, 403))
        customer_client = APIClient()
        customer_client.force_authenticate(user=self.customer)
        self.assertEqual(customer_client.post(url, {"code": "SNEAK"}, format="json").status_code, 403)
        self.assertFalse(PromotionCode.objects.filter(code="SNEAK").exists())

    def test_a_promotion_can_be_created_together_with_its_codes(self):
        created = self.admin_client.post("/api/admin/promotions/", {
            "name": "Launch offer",
            "benefit_type": "percentage",
            "value": 20,
            "status": "active",
            "requires_code": True,
            "new_codes": [
                {"code": " welcome 20 ", "max_redemptions": 50, "is_public": True},
                {"code": "PARTNER"},
            ],
        }, format="json")
        self.assertEqual(created.status_code, 201, created.content)
        promotion = Promotion.objects.get(pk=created.json()["id"])
        rows = {row.code: row for row in promotion.codes.all()}
        self.assertEqual(sorted(rows), ["PARTNER", "WELCOME20"])
        self.assertEqual(rows["WELCOME20"].max_redemptions, 50)
        # `is_public` defaults on, so a launch code is redeemable from the offer page
        # without the admin ticking anything else.
        self.assertTrue(rows["PARTNER"].is_public)
        # The codes in the batch satisfy the activation rule: one save, live offer.
        self.assertTrue(created.json()["is_live"])

    def test_activating_a_coded_offer_without_a_code_is_still_blocked(self):
        response = self.admin_client.post("/api/admin/promotions/", {
            "name": "Codeless", "benefit_type": "percentage", "value": 10, "status": "active",
            "requires_code": True,
        }, format="json")
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("requires_code", response.json())
        self.assertFalse(Promotion.objects.filter(name="Codeless").exists())

    def test_a_code_repeated_within_one_batch_is_a_validation_error(self):
        response = self.admin_client.post("/api/admin/promotions/", {
            "name": "Duplicated", "benefit_type": "percentage", "value": 10, "status": "draft",
            "requires_code": True, "new_codes": [{"code": "SAME"}, {"code": "same"}],
        }, format="json")
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("new_codes", response.json())
        self.assertFalse(Promotion.objects.filter(name="Duplicated").exists())
        self.assertFalse(PromotionCode.objects.filter(code="SAME").exists())

    def test_a_code_that_already_exists_names_the_offending_row(self):
        other = self.promotion(name="Other campaign")
        PromotionCode.objects.create(promotion=other, code="TAKEN")
        response = self.admin_client.post("/api/admin/promotions/", {
            "name": "Partial", "benefit_type": "percentage", "value": 10, "status": "draft",
            "requires_code": True, "new_codes": [{"code": "FREE"}, {"code": "TAKEN"}],
        }, format="json")
        self.assertEqual(response.status_code, 400, response.content)
        # DRF reports nested `many=True` failures keyed by list index, which is what
        # lets the form point at the rejected row instead of failing the whole save.
        self.assertEqual(
            response.json()["new_codes"], {"1": {"code": ["That code is already used by another offer."]}},
        )
        self.assertFalse(Promotion.objects.filter(name="Partial").exists())

    def test_a_database_failure_leaves_no_promotion_behind(self):
        # Nothing wraps serializer.save() in a transaction, so the serializer owns the
        # all-or-nothing promise: a failed code row cannot orphan a promotion.
        with patch(
            "apps.promotions.models.PromotionCode.save", side_effect=[None, RuntimeError("insert failed")],
        ):
            response = self.admin_client.post("/api/admin/promotions/", {
                "name": "Half saved", "benefit_type": "percentage", "value": 10, "status": "draft",
                "new_codes": [{"code": "A1"}, {"code": "A2"}],
            }, format="json")
        self.assertEqual(response.status_code, 500, response.content)
        self.assertFalse(Promotion.objects.filter(name="Half saved").exists())

    def test_public_flag_round_trips_through_the_code_endpoints(self):
        promotion = self.promotion(name="Toggleable", requires_code=True)
        created = self.admin_client.post(
            f"/api/admin/promotions/{promotion.pk}/codes/",
            {"code": "HIDDEN", "is_public": False}, format="json",
        )
        self.assertEqual(created.status_code, 201, created.content)
        self.assertFalse(created.json()["is_public"])

        toggled = self.admin_client.patch(
            f"/api/admin/promotions/codes/{created.json()['id']}/", {"is_public": True}, format="json",
        )
        self.assertEqual(toggled.status_code, 200, toggled.content)
        self.assertTrue(toggled.json()["is_public"])
        self.assertEqual(
            PromotionCode.objects.get(pk=created.json()["id"]).code, "HIDDEN",
        )


class PromotionCodeVisibilityTests(PromotionTestCase):
    """What a visitor may see and redeem without being handed a code."""

    def setUp(self):
        self.api = APIClient()

    def seed(self, **overrides):
        promotion = self.promotion(name="Twenty percent off", value=20, requires_code=True, **overrides)
        PromotionCode.objects.create(promotion=promotion, code="OPEN", is_public=True)
        PromotionCode.objects.create(promotion=promotion, code="VIP", is_public=False)
        PromotionCode.objects.create(promotion=promotion, code="RETIRED", is_public=True, is_active=False)
        return promotion

    def test_public_payload_lists_active_public_codes_only(self):
        promotion = self.seed()
        detail = self.api.get(f"/api/promotions/{promotion.slug}/")
        self.assertEqual(detail.status_code, 200, detail.content)
        self.assertEqual(detail.json()["public_codes"], ["OPEN"])
        self.assertNotIn("VIP", detail.content.decode())
        self.assertNotIn("RETIRED", detail.content.decode())

        listed = self.api.get("/api/promotions/active/")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json()[0]["public_codes"], ["OPEN"])

    def test_landing_page_reveals_the_public_code_and_carries_it_into_checkout(self):
        promotion = self.seed()
        response = self.api.get(f"/offers/{promotion.slug}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Use code")
        self.assertContains(response, "OPEN")
        # The claim button hands the code to the order page, which already reads it
        # from the query string, so the customer redeems without typing anything.
        self.assertContains(response, "code=OPEN")
        self.assertNotContains(response, "VIP")

    def test_landing_page_stays_quiet_when_no_code_is_shareable(self):
        promotion = self.promotion(name="Private only", requires_code=True)
        PromotionCode.objects.create(promotion=promotion, code="SECRET", is_public=False)
        response = self.api.get(f"/offers/{promotion.slug}/")
        self.assertContains(response, promotion.name)
        self.assertNotContains(response, "SECRET")
        self.assertNotContains(response, "Use code")

    def test_a_shown_code_actually_redeems_at_checkout(self):
        self.seed()
        response = self.api.post("/api/orders/quote/", {
            "order_mode": "catalogue",
            "product_id": self.product.pk,
            "product_quantity": 1,
            "promotion_code": "OPEN",
        }, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["discount_total"], 600)

    def test_a_withheld_code_still_works_for_the_customer_who_has_it(self):
        self.seed()
        response = self.api.post("/api/orders/quote/", {
            "order_mode": "catalogue",
            "product_id": self.product.pk,
            "product_quantity": 1,
            "promotion_code": "VIP",
        }, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["discount_total"], 600)

