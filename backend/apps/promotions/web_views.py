from django.conf import settings
from django.shortcuts import get_object_or_404
from django.views.generic import TemplateView

from .models import Promotion


class PromotionLandingView(TemplateView):
    template_name = "promotions/landing.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        promotion = get_object_or_404(
            Promotion.objects.select_related("free_product", "eligible_product").prefetch_related("codes"),
            slug=kwargs["slug"],
            status__in=[Promotion.Status.ACTIVE, Promotion.Status.PAUSED, Promotion.Status.ENDED],
        )
        product = promotion.free_product or promotion.eligible_product
        # Only codes the admin marked as shareable appear on a page anyone can open;
        # private codes remain redeemable but are never named here.
        display_code = promotion.codes.filter(is_active=True, is_public=True).first()
        context.update({
            "frontend_url": settings.FRONTEND_URL.rstrip("/"),
            "promotion": promotion,
            "product": product,
            "display_code": display_code,
            "page_title": promotion.landing_title or promotion.name,
            "page_description": promotion.landing_message or promotion.description or "A limited-time printing offer.",
        })
        return context
