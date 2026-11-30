import secrets
import threading

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db import connection, transaction
from django.db.models import Count, Max, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from apps.activitylog.services import log_activity, model_snapshot
from apps.pricing.views import IsShopAdmin
from apps.promotions.models import Promotion, PromotionEvent
from apps.promotions.services import record_event

from .serializers import (
    CustomerSerializer,
    CustomerTypeaheadSerializer,
    EmailTokenObtainPairSerializer,
    MeSerializer,
    PasswordChangeSerializer,
    RegisterSerializer,
    SetupSerializer,
    StaffMemberSerializer,
    StaffMemberWriteSerializer,
)
from .models import BootstrapState
from .services import VerificationError, claim_guest_orders, send_verification_email, verify_email_token
from .token_views import (
    AuthRateThrottle,
    maybe_set_refresh_cookie,
    revoke_user_refresh_tokens,
)

User = get_user_model()
_BOOTSTRAP_LOCK = threading.Lock()


class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [AuthRateThrottle]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        promotion_identifier = request.data.get("promotion")
        if promotion_identifier:
            promotion = (
                Promotion.objects.filter(pk=promotion_identifier).first()
                if str(promotion_identifier).isdigit()
                else Promotion.objects.filter(slug=promotion_identifier).first()
            )
            if promotion is not None:
                if not user.signup_campaign:
                    user.signup_campaign = promotion.slug
                    user.save(update_fields=["signup_campaign"])
                record_event(
                    promotion=promotion,
                    event_type=PromotionEvent.EventType.SIGNUP,
                    user=user,
                    utm=user.signup_utm,
                )
        send_verification_email(user)
        return Response(MeSerializer(user).data, status=201)


class EmailVerificationView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [AuthRateThrottle]

    def post(self, request):
        try:
            user, claimed = verify_email_token(request.data.get("token", ""))
        except VerificationError as exc:
            return Response({"detail": str(exc), "code": "invalid_verification"}, status=400)
        return Response({
            "detail": "Email verified.",
            "email_verified": True,
            "claimed_orders": claimed,
            "user": MeSerializer(user).data,
        })


class ResendVerificationView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AuthRateThrottle]

    def post(self, request):
        if request.user.email_verified:
            return Response({"detail": "Your email is already verified."})
        send_verification_email(request.user)
        return Response({"detail": "Verification email sent."})


class ClaimGuestOrdersView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AuthRateThrottle]

    def post(self, request):
        try:
            claimed = claim_guest_orders(request.user, tracking_id=request.data.get("tracking_id", ""))
        except VerificationError as exc:
            return Response({"detail": str(exc), "code": "verification_required"}, status=403)
        return Response({"claimed_orders": claimed, "count": len(claimed)})


class SetupView(APIView):
    """One-time first-run bootstrap protected by a configured setup token.

    GET reports whether setup is needed. POST requires the out-of-band setup
    token and serializes creation on the singleton bootstrap row in production.
    """

    permission_classes = [permissions.AllowAny]
    throttle_classes = [AuthRateThrottle]

    @staticmethod
    def _admin_exists() -> bool:
        return User.objects.filter(role=User.Role.ADMIN).exists()

    @classmethod
    def _needs_setup(cls, state: BootstrapState | None = None) -> bool:
        state = state or BootstrapState.get_solo()
        return not state.initialized and not cls._admin_exists()

    def get(self, request):
        return Response({
            "needs_setup": self._needs_setup(),
            "setup_token_required": True,
        })

    def post(self, request):
        configured_token = settings.SETUP_TOKEN
        supplied_token = request.headers.get("X-Setup-Token") or request.data.get("setup_token", "")
        if not configured_token or not secrets.compare_digest(
            str(supplied_token or ""), configured_token,
        ):
            return Response(
                {"detail": "A valid one-time setup token is required.", "code": "setup_token_required"},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = SetupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # PostgreSQL uses the singleton row lock. The process lock also makes
        # the development SQLite path deterministic without pretending SQLite
        # has production-grade row locking.
        with _BOOTSTRAP_LOCK, transaction.atomic():
            state, _ = BootstrapState.objects.get_or_create(pk=1)
            if connection.vendor == "postgresql":
                state = BootstrapState.objects.select_for_update().get(pk=state.pk)
            if not self._needs_setup(state):
                return Response({"detail": "Setup has already been completed."}, status=403)
            user = serializer.save()
            state.initialized = True
            state.initialized_at = timezone.now()
            state.initialized_by = user
            state.save(update_fields=["initialized", "initialized_at", "initialized_by"])

        refresh = EmailTokenObtainPairSerializer.get_token(user)
        response = Response(
            {
                "refresh": str(refresh),
                "access": str(refresh.access_token),
                "user": MeSerializer(user).data,
            },
            status=status.HTTP_201_CREATED,
        )
        maybe_set_refresh_cookie(request, response, str(refresh))
        return response


class PasswordChangeView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AuthRateThrottle]

    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            request.user.set_password(serializer.validated_data["new_password"])
            request.user.save(update_fields=["password"])
            revoke_user_refresh_tokens(request.user)
        return Response({"detail": "Password changed. Please log in again."})


class LoginView(TokenObtainPairView):
    serializer_class = EmailTokenObtainPairSerializer


class MeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response(MeSerializer(request.user).data)

    def patch(self, request):
        serializer = MeSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class AdminCustomersView(APIView):
    """Owner-only registered-customer lookup and directory.

    The legacy list response remains available for the order-creation typeahead.
    Passing ``page`` opts into the paginated directory response.
    """

    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def get(self, request):
        search = request.query_params.get("search", "").strip()
        customers = User.objects.filter(role=User.Role.CLIENT)
        if search:
            customers = customers.filter(
                Q(email__icontains=search) | Q(first_name__icontains=search)
                | Q(last_name__icontains=search) | Q(phone__icontains=search)
                | Q(facebook_handle__icontains=search)
            )

        if "page" in request.query_params:
            customers = customers.annotate(
                order_count=Count("orders"),
                last_order_at=Max("orders__created_at"),
            )
            try:
                page_size = max(1, min(int(request.query_params.get("page_size", 25)), 100))
            except (TypeError, ValueError):
                page_size = 25
            try:
                page_number = max(1, int(request.query_params.get("page", 1)))
            except (TypeError, ValueError):
                page_number = 1
            paginator = Paginator(customers.order_by("-date_joined", "-id"), page_size)
            page = paginator.get_page(page_number)
            return Response({
                "page": page.number,
                "page_size": page_size,
                "count": page.paginator.count,
                "num_pages": page.paginator.num_pages,
                "has_next": page.has_next(),
                "has_previous": page.has_previous(),
                "results": CustomerSerializer(page.object_list, many=True).data,
            })

        return Response(
            CustomerTypeaheadSerializer(customers.order_by("email")[:20], many=True).data
        )


class AdminStaffView(APIView):
    """User management (owner-only): list and create shop-side accounts.

    GET  /api/admin/users/           -> every admin + approver account
    POST /api/admin/users/           -> create an approver or a second admin

    Added so a shop can hand the approval queue to another person: an
    ``approver`` may work the review queue but cannot open pricing, printer
    credentials, payment settings or this list (see ``IsShopStaff``).
    """

    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def get(self, request):
        search = request.query_params.get("search", "").strip()
        staff = User.objects.filter(role__in=[User.Role.ADMIN, User.Role.APPROVER]).order_by("email")
        if search:
            staff = staff.filter(
                Q(email__icontains=search) | Q(first_name__icontains=search)
                | Q(last_name__icontains=search) | Q(phone__icontains=search)
            )
        return Response(StaffMemberSerializer(staff, many=True).data)

    def post(self, request):
        request_id = str(getattr(request, "request_id", "") or "")
        serializer = StaffMemberWriteSerializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
        except serializers.ValidationError as exc:
            log_activity(
                request.user, "staff.create", object_type="user",
                object_repr=str(request.data.get("email") or "New staff account"),
                detail="Staff account validation failed.", changes={"errors": exc.detail},
                outcome="failure", request_id=request_id,
            )
            raise
        user = serializer.save()
        log_activity(
            request.user, "staff.create", object_type="user",
            object_repr=user.email, object_id=user.pk,
            changes={"before": None, "after": model_snapshot(user, (
                "email", "first_name", "last_name", "phone", "role", "is_active",
                "is_staff", "is_superuser",
            ))},
            request_id=request_id,
        )
        return Response(StaffMemberSerializer(user).data, status=status.HTTP_201_CREATED)


class AdminStaffDetailView(APIView):
    """User management (owner-only): edit, re-role or deactivate one account.

    PATCH  -> names, phone, role, password, active flag
    DELETE -> deactivate (soft): the account keeps its order history

    Guards: an owner may never demote or deactivate themselves, and the last
    active owner can never be removed — that would lock the shop out of its own
    configuration.
    """

    permission_classes = [permissions.IsAuthenticated, IsShopAdmin]

    def _staff_or_404(self, pk: int) -> User:
        user = get_object_or_404(
            User.objects.filter(role__in=[User.Role.ADMIN, User.Role.APPROVER]), pk=pk,
        )
        return user

    def _failure(self, request, target: User, action: str, detail: str, *, code: str):
        log_activity(
            request.user, f"staff.{action}", object_type="user",
            object_repr=target.email, object_id=target.pk, detail=detail,
            changes={"before": model_snapshot(target, (
                "email", "first_name", "last_name", "phone", "role", "is_active",
                "is_staff", "is_superuser",
            )), "error_code": code},
            outcome="failure", request_id=str(getattr(request, "request_id", "") or ""),
        )

    def _would_remove_last_owner(self, target: User, *, removing: bool) -> bool:
        if not removing or not target.is_shop_admin:
            return False
        owners = User.objects.filter(
            role=User.Role.ADMIN, is_active=True,
        ).exclude(pk=target.pk)
        return not owners.exists()

    def get(self, request, pk):
        return Response(StaffMemberSerializer(self._staff_or_404(pk)).data)

    def patch(self, request, pk):
        target = self._staff_or_404(pk)
        request_id = str(getattr(request, "request_id", "") or "")
        before = model_snapshot(target, (
            "email", "first_name", "last_name", "phone", "role", "is_active",
            "is_staff", "is_superuser",
        ))
        old_role = target.role
        old_active = target.is_active
        demoting = "role" in request.data and request.data["role"] != User.Role.ADMIN
        deactivating = request.data.get("is_active") in (False, "false", "False", 0)
        if target.pk == request.user.pk and (demoting or deactivating):
            detail = "You cannot change your own role or deactivate your own account."
            self._failure(request, target, "update", detail, code="self_change_forbidden")
            return Response({"detail": detail}, status=400)
        if target.is_shop_admin and (demoting or deactivating) and self._would_remove_last_owner(target, removing=True):
            detail = "At least one active admin account is required."
            self._failure(request, target, "update", detail, code="last_admin_required")
            return Response({"detail": detail}, status=400)

        serializer = StaffMemberWriteSerializer(target, data=request.data, partial=True)
        try:
            serializer.is_valid(raise_exception=True)
        except serializers.ValidationError as exc:
            log_activity(
                request.user, "staff.update", object_type="user",
                object_repr=target.email, object_id=target.pk,
                detail="Staff account validation failed.",
                changes={"before": before, "errors": exc.detail},
                outcome="failure", request_id=request_id,
            )
            raise
        with transaction.atomic():
            user = serializer.save()
            if (
                old_role != user.role
                or old_active != user.is_active
                or bool(request.data.get("password"))
            ):
                revoke_user_refresh_tokens(user)
        if old_role != user.role:
            action = "demote" if user.role != User.Role.ADMIN else "promote"
        elif old_active and not user.is_active:
            action = "deactivate"
        elif not old_active and user.is_active:
            action = "reactivate"
        else:
            action = "update"
        detail = (
            f"Role changed {old_role} to {user.role}."
            if old_role != user.role else "Staff account updated."
        )
        if old_active != user.is_active:
            detail += f" Active {old_active} -> {user.is_active}."
        if request.data.get("password"):
            detail += " Password changed."
        log_activity(
            request.user, f"staff.{action}", object_type="user",
            object_repr=user.email, object_id=user.pk, detail=detail,
            changes={"before": before, "after": model_snapshot(user, before.keys())},
            request_id=request_id,
        )
        return Response(StaffMemberSerializer(user).data)

    def delete(self, request, pk):
        target = self._staff_or_404(pk)
        request_id = str(getattr(request, "request_id", "") or "")
        before = model_snapshot(target, (
            "email", "first_name", "last_name", "phone", "role", "is_active",
            "is_staff", "is_superuser",
        ))
        if target.pk == request.user.pk:
            detail = "You cannot deactivate your own account."
            self._failure(request, target, "deactivate", detail, code="self_change_forbidden")
            return Response({"detail": detail}, status=400)
        if self._would_remove_last_owner(target, removing=True):
            detail = "At least one active admin account is required."
            self._failure(request, target, "deactivate", detail, code="last_admin_required")
            return Response({"detail": detail}, status=400)
        with transaction.atomic():
            target.is_active = False
            target.save(update_fields=["is_active"])
            revoke_user_refresh_tokens(target)
        log_activity(
            request.user, "staff.deactivate", object_type="user",
            object_repr=target.email, object_id=target.pk,
            detail="Account deactivated (order history kept).",
            changes={"before": before, "after": model_snapshot(target, before.keys())},
            request_id=request_id,
        )
        return Response(StaffMemberSerializer(target).data)
