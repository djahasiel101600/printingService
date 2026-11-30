from django.urls import path

from .token_views import (
    BearerTokenRefreshView,
    CookieLogoutView,
    CookieTokenObtainView,
    CookieTokenRefreshView,
    CSRFTokenView,
    LegacyBearerExchangeView,
)
from .views import (
    AdminCustomersView,
    AdminStaffDetailView,
    AdminStaffView,
    ClaimGuestOrdersView,
    EmailVerificationView,
    LoginView,
    MeView,
    PasswordChangeView,
    RegisterView,
    ResendVerificationView,
    SetupView,
)

urlpatterns = [
    path("auth/register/", RegisterView.as_view(), name="auth-register"),
    path("auth/verify-email/", EmailVerificationView.as_view(), name="auth-verify-email"),
    path("auth/verify-email/resend/", ResendVerificationView.as_view(), name="auth-resend-verification"),
    path("auth/guest-orders/claim/", ClaimGuestOrdersView.as_view(), name="auth-claim-guest-orders"),
    path("auth/setup/", SetupView.as_view(), name="auth-setup"),
    path("auth/token/", LoginView.as_view(), name="auth-token"),
    path("auth/token/refresh/", BearerTokenRefreshView.as_view(), name="auth-token-refresh"),
    path("auth/csrf/", CSRFTokenView.as_view(), name="auth-csrf"),
    path("auth/cookie/", CookieTokenObtainView.as_view(), name="auth-cookie"),
    path("auth/cookie/refresh/", CookieTokenRefreshView.as_view(), name="auth-cookie-refresh"),
    path("auth/cookie/logout/", CookieLogoutView.as_view(), name="auth-cookie-logout"),
    path("auth/cookie/exchange/", LegacyBearerExchangeView.as_view(), name="auth-cookie-exchange"),
    path("auth/password/", PasswordChangeView.as_view(), name="auth-password-change"),
    path("auth/me/", MeView.as_view(), name="auth-me"),
    path("admin/customers/", AdminCustomersView.as_view(), name="admin-customers"),
    # User management: admins + approvers (owner-only, see AdminStaffView).
    path("admin/users/", AdminStaffView.as_view(), name="admin-users"),
    path("admin/users/<int:pk>/", AdminStaffDetailView.as_view(), name="admin-user-detail"),
]
