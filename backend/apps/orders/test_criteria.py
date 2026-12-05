"""Pre-order validation-criteria enforcement at order creation, quote, re-upload."""
import io
import json

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from pypdf import PdfWriter
from rest_framework.test import APIClient

from apps.catalogue.models import Product
from apps.orders.models import Order
from apps.promotions.models import Promotion, PromotionCode


def make_image(width: int = 400, height: int = 300, fmt: str = "PNG") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "tomato").save(buffer, format=fmt)
    return buffer.getvalue()


def make_pdf(pages: int = 1) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def jpeg_file(name="photo.jpg", width=700, height=700):
    return SimpleUploadedFile(name, make_image(width, height, "JPEG"), content_type="image/jpeg")


def png_file(name="photo.png", width=400, height=300):
    return SimpleUploadedFile(name, make_image(width, height, "PNG"), content_type="image/png")


def pdf_file(name="doc.pdf"):
    return SimpleUploadedFile(name, make_pdf(1), content_type="application/pdf")


@override_settings(EMAIL_NOTIFICATIONS_ENABLED=False, EPSON_MOCK_MODE=True)
class OrderCriteriaEnforcementTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.customer = User.objects.create(
            username="criteria-customer@example.com", email="criteria-customer@example.com",
            role=User.Role.CLIENT, first_name="Cleo", last_name="Reyes",
        )
        self.guest = APIClient()
        self.customer_api = APIClient()
        self.customer_api.force_authenticate(user=self.customer)
        self.product = Product.objects.create(
            name="2x2 ID Picture", slug="criteria-2x2-id-picture", category="ID photos",
            price=3000, unit_label="piece", min_quantity=1, max_quantity=99, is_active=True,
            default_spec={"media_size": "ps_a4", "color_mode": "color", "copies": 1},
        )

    def set_criteria(self, rules, product=None):
        target = product or self.product
        target.validation_criteria = rules
        target.save(update_fields=["validation_criteria", "updated_at"])

    def create_active_promotion(self, **kwargs):
        defaults = {
            "name": "Criteria Promo", "benefit_type": Promotion.BenefitType.FIXED_AMOUNT,
            "value": 100, "status": Promotion.Status.ACTIVE,
            "eligible_product": self.product,
        }
        defaults.update(kwargs)
        return Promotion.objects.create(**defaults)

    def catalogue_post(self, client=None, files=None, promotion=None, code="", extra=None):
        data = {
            "order_mode": "catalogue",
            "product_id": self.product.id,
            "product_quantity": 2,
            "files": files if files is not None else [jpeg_file()],
            "spec": json.dumps({}),
            "per_file_specs": "[]",
        }
        if promotion is not None:
            data["promotion"] = promotion.id
        if code:
            data["promotion_code"] = code
        data.update(extra or {})
        return (client or self.customer_api).post("/api/orders/", data, format="multipart")

    def quote(self, promotion=None, code=""):
        data = {"order_mode": "catalogue", "product_id": self.product.id, "product_quantity": 2}
        if promotion is not None:
            data["promotion"] = promotion.id
        if code:
            data["promotion_code"] = code
        return self.guest.post("/api/orders/quote/", data, format="json")

    # -- backward compatibility ------------------------------------------------

    def test_product_without_criteria_behaves_as_before(self):
        response = self.catalogue_post()
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(Order.objects.count(), 1)

    # -- file rules ------------------------------------------------------------

    def test_required_file_type_rejects_wrong_mime(self):
        self.set_criteria([{"type": "required_file_type", "accept": ["image/jpeg"]}])
        response = self.catalogue_post(files=[png_file()])
        self.assertEqual(response.status_code, 400)
        body = response.json()
        self.assertEqual(body["code"], "criteria_not_met")
        self.assertEqual(body["failures"][0]["type"], "required_file_type")
        self.assertEqual(body["failures"][0]["actual"], ["image/png"])
        self.assertIn("JPEG", body["failures"][0]["hint"])
        self.assertEqual(Order.objects.count(), 0)

    def test_required_file_type_accepts_matching_mime(self):
        self.set_criteria([{"type": "required_file_type", "accept": ["image/jpeg", "image/png"]}])
        self.assertEqual(self.catalogue_post().status_code, 201)

    def test_min_resolution_rejects_small_image(self):
        self.set_criteria([{"type": "min_resolution", "width": 600, "height": 600}])
        response = self.catalogue_post(files=[jpeg_file(width=400, height=800)])
        self.assertEqual(response.status_code, 400)
        body = response.json()
        self.assertEqual(body["failures"][0]["type"], "min_resolution")
        self.assertEqual(body["failures"][0]["required"], {"width": 600, "height": 600})
        self.assertEqual(body["failures"][0]["actual"], {"width": 400, "height": 800})

    def test_min_resolution_accepts_large_image_and_rejects_pdf(self):
        self.set_criteria([{"type": "min_resolution", "width": 600, "height": 600}])
        self.assertEqual(self.catalogue_post(files=[jpeg_file(width=601, height=900)]).status_code, 201)
        response = self.catalogue_post(files=[pdf_file("scan.pdf")])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["failures"][0]["type"], "min_resolution")

    def test_file_size_bounds(self):
        # A 700x700 JPEG is tiny; demand an implausible minimum instead.
        self.set_criteria([{"type": "minimum_file_size", "bytes": 50_000_000}])
        response = self.catalogue_post()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["failures"][0]["type"], "minimum_file_size")

        self.set_criteria([{"type": "maximum_file_size", "bytes": 10}])
        response = self.catalogue_post()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["failures"][0]["type"], "maximum_file_size")

    # -- order-level fields ------------------------------------------------------

    def test_required_fields_missing_instructions(self):
        self.set_criteria([{"type": "required_fields", "fields": ["instructions"]}])
        response = self.catalogue_post()
        self.assertEqual(response.status_code, 400)
        failure = response.json()["failures"][0]
        self.assertEqual(failure["type"], "required_fields")
        self.assertEqual(failure["actual"], ["instructions"])

        response = self.catalogue_post(extra={
            "per_file_specs": json.dumps([{"free_text_instructions": "Two copies, white background."}]),
        })
        self.assertEqual(response.status_code, 201, response.content)

    def test_required_fields_satisfied_from_registered_account(self):
        self.set_criteria([{"type": "required_fields", "fields": ["guest_name", "guest_contact_value"]}])
        # The authenticated customer has an email on file, so the rule passes
        # even though no guest fields were submitted.
        self.assertEqual(self.catalogue_post().status_code, 201)

    # -- promotion interaction ---------------------------------------------------

    def test_promotion_criteria_apply_in_custom_mode(self):
        promo = self.create_active_promotion(eligible_product=None, validation_criteria=[
            {"type": "minimum_files", "value": 2},
        ])
        response = self.customer_api.post("/api/orders/", {
            "order_mode": "custom",
            "files": [jpeg_file()],
            "spec": json.dumps({}),
            "per_file_specs": "[]",
            "promotion": promo.id,
        }, format="multipart")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "criteria_not_met")
        self.assertEqual(response.json()["failures"][0]["type"], "minimum_files")

    def test_promotion_and_product_criteria_merge_strictest_wins(self):
        self.set_criteria([{"type": "min_resolution", "width": 600, "height": 600}])
        promo = self.create_active_promotion(validation_criteria=[
            {"type": "min_resolution", "width": 500, "height": 900},
        ])
        # 650x800 satisfies the product but not the strictest merged bound (600x900).
        response = self.catalogue_post(files=[jpeg_file(width=650, height=800)], promotion=promo)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["failures"][0]["required"], {"width": 600, "height": 900})
        self.assertEqual(self.catalogue_post(
            files=[jpeg_file(width=650, height=950)], promotion=promo,
        ).status_code, 201)

    def test_conflicting_accept_types_rejected_as_conflict(self):
        self.set_criteria([{"type": "required_file_type", "accept": ["image/jpeg"]}])
        promo = self.create_active_promotion(validation_criteria=[
            {"type": "required_file_type", "accept": ["application/pdf"]},
        ])
        response = self.catalogue_post(promotion=promo)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "criteria_conflict")
        self.assertEqual(Order.objects.count(), 0)

    def test_promotion_with_code_criteria_enforced(self):
        promo = self.create_active_promotion(requires_code=True, validation_criteria=[
            {"type": "required_file_type", "accept": ["image/png"]},
        ])
        PromotionCode.objects.create(code="PHOTOONLY", promotion=promo)
        response = self.catalogue_post(files=[jpeg_file()], code="PHOTOONLY")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["failures"][0]["type"], "required_file_type")

    @override_settings(ASYNC_FILE_PROCESSING_ENABLED=False, EPSON_MOCK_MODE=True)
    def test_buy1take1_still_enforces_merged_criteria(self):
        promo = self.create_active_promotion(
            name="Buy 1 Take 1 ID pics", benefit_type=Promotion.BenefitType.BUY1TAKE1, value=0,
            # Unlimited per customer, so the criteria under test decide the outcome and
            # not the free-piece budget (see promotions/tests.py for that).
            per_customer_limit=0,
            validation_criteria=[{"type": "required_file_type", "accept": ["image/png"]}],
        )
        # The two-piece order earns two free ones, but the upload breaks the rule.
        rejected = self.catalogue_post(promotion=promo)
        self.assertEqual(rejected.status_code, 400, rejected.content)
        self.assertEqual(rejected.json()["code"], "criteria_not_met")
        self.assertEqual(rejected.json()["failures"][0]["type"], "required_file_type")
        self.assertEqual(Order.objects.count(), 0)

        accepted = self.catalogue_post(files=[png_file()], promotion=promo)
        self.assertEqual(accepted.status_code, 201, accepted.content)
        order = Order.objects.get(pk=accepted.json()["order"]["id"])
        # Two bought pieces become four printed ones at 30.00, one quote line per side.
        self.assertEqual(order.product_quantity, 4)
        self.assertEqual(
            (order.gross_subtotal, order.discount_total, order.subtotal), (12000, 6000, 6000),
        )
        self.assertEqual(order.quote_breakdown[-1]["kind"], "buy1take1")
        self.assertEqual(order.quote_breakdown[-1]["label"], "Buy 1 Take 1 — 2 free")
        response_quote = accepted.json()["quote"]
        self.assertEqual(
            (response_quote["paid_quantity"], response_quote["bonus_quantity"]), (2, 2),
        )

        quote = self.quote(promotion=promo).json()
        self.assertEqual(quote["lines"][-1]["kind"], "buy1take1")
        self.assertEqual(quote["applied_promotions"][0]["free_units"], 2)
        self.assertEqual([rule["type"] for rule in quote["criteria"]["rules"]], ["required_file_type"])

    # -- quote surface -----------------------------------------------------------

    def test_quote_exposes_merged_criteria_hints(self):
        self.set_criteria([{"type": "minimum_files", "value": 1, "message": "Bring one clear photo."}])
        promo = self.create_active_promotion(validation_criteria=[
            {"type": "required_file_type", "accept": ["image/jpeg", "image/png"]},
        ])
        response = self.quote(promotion=promo)
        self.assertEqual(response.status_code, 200, response.content)
        criteria = response.json()["criteria"]
        self.assertEqual(len(criteria["rules"]), 2)
        self.assertIn("Bring one clear photo.", criteria["hints"])
        self.assertTrue(any("JPEG" in hint for hint in criteria["hints"]))

    def test_quote_without_criteria_returns_empty_rules(self):
        criteria = self.quote().json()["criteria"]
        self.assertEqual(criteria["rules"], [])
        self.assertEqual(criteria["hints"], [])

    # -- re-upload bypass --------------------------------------------------------

    def test_reupload_cannot_bypass_product_criteria(self):
        self.set_criteria([{"type": "required_file_type", "accept": ["image/jpeg"]}])
        created = self.catalogue_post()
        self.assertEqual(created.status_code, 201, created.content)
        order = created.json()["order"]
        Order.objects.filter(pk=order["id"]).update(status=Order.Status.REVISION_REQUESTED)
        response = self.customer_api.post(
            f"/api/orders/{order['id']}/files/{order['files'][0]['id']}/reupload/",
            {"file": pdf_file("replacement.pdf")}, format="multipart",
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(response.json()["code"], "criteria_not_met")
        # A valid replacement still succeeds.
        ok = self.customer_api.post(
            f"/api/orders/{order['id']}/files/{order['files'][0]['id']}/reupload/",
            {"file": jpeg_file("replacement.jpg")}, format="multipart",
        )
        self.assertEqual(ok.status_code, 200, ok.content)
