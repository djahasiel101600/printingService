from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth import get_user_model
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import permissions, serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenViewBase

from .serializers import EmailTokenObtainPairSerializer, MeSerializer


class AuthRateThrottle(ScopedRateThrottle):
    scope = "auth"


class BearerChallengeAuthentication(JWTAuthentication):
    """Advertise Bearer challenges without parsing tokens on cookie endpoints."""

    def authenticate(self, request):
        return None


def _allowed_origins() -> set[str]:
    origins = {
        str(origin).rstrip("/")
        for origin in (
            *getattr(settings, "CORS_ALLOWED_ORIGINS", ()),
            *getattr(settings, "CSRF_TRUSTED_ORIGINS", ()),
        )
        if origin
    }
    frontend = urlsplit(settings.FRONTEND_URL)
    if frontend.scheme and frontend.netloc:
        origins.add(f"{frontend.scheme}://{frontend.netloc}".rstrip("/"))
    return origins


def require_trusted_origin(request) -> None:
    """Reject missing, null, or unapproved origins on cookie-session writes."""

    origin = request.headers.get("Origin")
    if not origin:
        referer = request.headers.get("Referer")
        if referer:
            parsed = urlsplit(referer)
            if parsed.scheme and parsed.netloc:
                origin = f"{parsed.scheme}://{parsed.netloc}"
    if not origin or origin == "null" or origin.rstrip("/") not in _allowed_origins():
        raise PermissionDenied("A trusted browser origin is required.")


def _cookie_options() -> dict:
    return {
        "httponly": True,
        "secure": settings.AUTH_COOKIE_SECURE,
        "samesite": settings.AUTH_COOKIE_SAMESITE,
        "path": settings.AUTH_COOKIE_PATH,
        "domain": settings.AUTH_COOKIE_DOMAIN,
    }


def set_refresh_cookie(response: Response, refresh_token: str) -> None:
    response.set_cookie(
        settings.AUTH_COOKIE_NAME,
        refresh_token,
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        **_cookie_options(),
    )


def clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        settings.AUTH_COOKIE_NAME,
        path=settings.AUTH_COOKIE_PATH,
        domain=settings.AUTH_COOKIE_DOMAIN,
        samesite=settings.AUTH_COOKIE_SAMESITE,
    )


def maybe_set_refresh_cookie(request, response: Response, refresh_token: str) -> None:
    """Set a cookie for browsers while retaining bearer setup compatibility."""

    if not (request.headers.get("Origin") or request.headers.get("Referer")):
        return
    require_trusted_origin(request)
    set_refresh_cookie(response, refresh_token)
    response.data.pop("refresh", None)
    response["X-CSRFToken"] = get_token(request)


def revoke_user_refresh_tokens(user) -> int:
    """Blacklist every outstanding refresh token for a security-sensitive change."""

    token_ids = list(
        OutstandingToken.objects.filter(user=user).exclude(
            id__in=BlacklistedToken.objects.filter(token__user=user).values("token_id")
        ).values_list("id", flat=True)
    )
    if not token_ids:
        return 0
    BlacklistedToken.objects.bulk_create(
        [BlacklistedToken(token_id=token_id) for token_id in token_ids],
        ignore_conflicts=True,
    )
    return len(token_ids)


class TrustedCookieView(APIView):
    """Base for state-changing browser session endpoints."""

    def initial(self, request, *args, **kwargs):
        require_trusted_origin(request)
        return super().initial(request, *args, **kwargs)


@method_decorator(csrf_protect, name="dispatch")
class CSRFTokenView(APIView):
    permission_classes = [permissions.AllowAny]

    @method_decorator(ensure_csrf_cookie)
    def get(self, request):
        token = get_token(request)
        response = Response({"detail": "CSRF cookie set.", "csrf_token": token})
        response["X-CSRFToken"] = token
        return response


@method_decorator(csrf_protect, name="dispatch")
class CookieTokenObtainView(TrustedCookieView, TokenObtainPairView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = [BearerChallengeAuthentication]
    throttle_classes = [AuthRateThrottle]
    serializer_class = EmailTokenObtainPairSerializer

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        if response.status_code == status.HTTP_200_OK:
            refresh_token = response.data.pop("refresh")
            set_refresh_cookie(response, refresh_token)
            response["X-CSRFToken"] = get_token(request)
        return response


class SafeTokenRefreshSerializer(TokenRefreshSerializer):
    def validate(self, attrs):
        try:
            return super().validate(attrs)
        except TokenError:
            raise InvalidToken("Refresh token is invalid or revoked.")
        except get_user_model().DoesNotExist:
            raise InvalidToken("Refresh token account no longer exists.")


class BearerTokenRefreshView(TokenViewBase):
    permission_classes = [permissions.AllowAny]
    authentication_classes = [BearerChallengeAuthentication]
    throttle_classes = [AuthRateThrottle]
    serializer_class = SafeTokenRefreshSerializer


class CookieTokenRefreshSerializer(SafeTokenRefreshSerializer):
    refresh = serializers.CharField(required=False, write_only=True)

    def validate(self, attrs):
        refresh_token = attrs.get("refresh") or self.context["request"].COOKIES.get(
            settings.AUTH_COOKIE_NAME
        )
        if not refresh_token:
            raise InvalidToken("Refresh token cookie is required.")
        attrs["refresh"] = refresh_token
        return super().validate(attrs)


@method_decorator(csrf_protect, name="dispatch")
class CookieTokenRefreshView(TrustedCookieView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = [BearerChallengeAuthentication]
    throttle_classes = [AuthRateThrottle]

    def post(self, request):
        serializer = CookieTokenRefreshSerializer(data={}, context={"request": request})
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        refresh_token = data.pop("refresh", None)
        response = Response(data)
        if refresh_token:
            set_refresh_cookie(response, refresh_token)
        response["X-CSRFToken"] = get_token(request)
        return response


@method_decorator(csrf_protect, name="dispatch")
class CookieLogoutView(TrustedCookieView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = [BearerChallengeAuthentication]
    throttle_classes = [AuthRateThrottle]

    def post(self, request):
        refresh_token = request.COOKIES.get(settings.AUTH_COOKIE_NAME)
        if refresh_token:
            try:
                RefreshToken(refresh_token).blacklist()
            except (TokenError, KeyError, ValueError):
                # Expired or malformed cookies still need to be cleared.
                pass
        response = Response({"detail": "Logged out."})
        clear_refresh_cookie(response)
        return response


@method_decorator(csrf_protect, name="dispatch")
class LegacyBearerExchangeView(TrustedCookieView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = [JWTAuthentication]
    throttle_classes = [AuthRateThrottle]

    def post(self, request):
        if not settings.LEGACY_BEARER_EXCHANGE_ENABLED:
            raise PermissionDenied("Legacy bearer exchange is disabled.")
        refresh = EmailTokenObtainPairSerializer.get_token(request.user)
        response = Response({
            "access": str(refresh.access_token),
            "user": MeSerializer(request.user).data,
        })
        set_refresh_cookie(response, str(refresh))
        response["X-CSRFToken"] = get_token(request)
        return response
