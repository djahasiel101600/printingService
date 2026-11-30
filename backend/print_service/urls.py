from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve as static_serve

from apps.common.health_views import liveness, metrics, readiness
from apps.payments.views import WebhookView
from apps.promotions.web_views import PromotionLandingView


urlpatterns = [
    path("api/health/", liveness, name="health"),
    path("api/health/live/", liveness, name="health-live"),
    path("api/health/ready/", readiness, name="health-ready"),
    path("api/metrics/", metrics, name="metrics"),
    path("django-admin/", admin.site.urls),
    path("api/", include("apps.accounts.urls")),
    path("api/", include("apps.catalogue.urls")),
    path("api/", include("apps.promotions.urls")),
    path("api/", include("apps.pricing.urls")),
    path("api/", include("apps.orders.urls")),
    path("api/", include("apps.payments.urls")),
    path("api/", include("apps.printing.urls")),
    path("api/", include("apps.activitylog.urls")),
    # PayMongo webhook alias. The canonical endpoint is /api/payments/webhook/;
    # this also accepts the short /webhook path some dashboards are configured
    # with (nginx forwards it here — see frontend/nginx.conf).
    re_path(r"^webhook/?$", WebhookView.as_view(), name="payments-webhook-alias"),
    path("offers/<str:slug>/", PromotionLandingView.as_view(), name="promotion-landing"),
]

# Serve collected static assets for the Django admin. Uploaded media is private
# and is reachable only through ownership-checked API endpoints.
urlpatterns += [
    re_path(r"^static/(?P<path>.*)$", static_serve, {"document_root": str(settings.STATIC_ROOT)}),
]
