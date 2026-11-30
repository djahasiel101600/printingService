from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer as BaseTokenObtainPairSerializer

User = get_user_model()


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True)
    marketing_opt_in = serializers.BooleanField(required=False, default=False)
    signup_source = serializers.CharField(max_length=80, required=False, allow_blank=True)
    signup_campaign = serializers.CharField(max_length=120, required=False, allow_blank=True)
    signup_utm = serializers.JSONField(required=False, default=dict)

    class Meta:
        model = User
        fields = [
            "id", "email", "first_name", "last_name", "phone", "facebook_handle", "password",
            "marketing_opt_in", "signup_source", "signup_campaign", "signup_utm",
        ]

    def validate_email(self, value):
        email = value.strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return email

    def validate_signup_utm(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Signup attribution must be an object.")
        return {str(key)[:40]: str(item)[:120] for key, item in value.items() if str(key).startswith("utm_")}

    def validate(self, attrs):
        candidate = User(**attrs)
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": exc.messages})
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password")
        marketing_opt_in = validated_data.pop("marketing_opt_in", False)
        user = User(**validated_data)
        user.set_password(password)
        user.role = User.Role.CLIENT
        user.username = validated_data.get("email")
        user.marketing_opt_in = marketing_opt_in
        user.marketing_opt_in_at = timezone.now() if marketing_opt_in else None
        user.save()
        return user


class SetupSerializer(serializers.ModelSerializer):
    """Creates the shop's first admin. Guarded by SetupView (only runs once)."""

    # Django's configured validators run against the candidate account in
    # validate(), including similarity checks that need user attributes.
    password = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "phone", "password"]

    def validate(self, attrs):
        try:
            validate_password(attrs["password"], user=User(**attrs))
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": exc.messages})
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = User(**validated_data)
        user.username = validated_data.get("email")  # AbstractUser requires a username
        user.set_password(password)
        user.role = User.Role.ADMIN
        # The shop owner is an application admin, not automatically a Django
        # superuser. Existing superusers are audited separately and preserved.
        user.is_staff = True
        user.is_superuser = False
        user.email_verified = True
        user.email_verified_at = timezone.now()
        user.save()
        return user


class MeSerializer(serializers.ModelSerializer):
    is_approver = serializers.BooleanField(read_only=True)
    can_review_orders = serializers.BooleanField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id", "email", "first_name", "last_name", "phone", "facebook_handle", "role",
            "is_shop_admin", "is_approver", "can_review_orders", "email_verified",
            "marketing_opt_in", "signup_source", "signup_campaign",
        ]
        read_only_fields = [
            "id", "email", "role", "is_shop_admin", "is_approver", "can_review_orders",
            "email_verified", "signup_source", "signup_campaign",
        ]

    def update(self, instance, validated_data):
        marketing_opt_in = validated_data.pop("marketing_opt_in", None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if marketing_opt_in is not None and marketing_opt_in != instance.marketing_opt_in:
            instance.marketing_opt_in = marketing_opt_in
            instance.marketing_opt_in_at = timezone.now() if marketing_opt_in else None
        instance.save()
        return instance


class CustomerTypeaheadSerializer(serializers.ModelSerializer):
    """Small legacy payload used while creating an order for a customer."""

    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "phone"]
        read_only_fields = fields


class CustomerSerializer(serializers.ModelSerializer):
    """Registered customer details for the owner-only customer directory."""

    order_count = serializers.IntegerField(read_only=True)
    last_order_at = serializers.DateTimeField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id", "email", "first_name", "last_name", "phone", "facebook_handle",
            "is_active", "email_verified", "marketing_opt_in", "signup_source", "signup_campaign",
            "date_joined", "last_login", "order_count", "last_order_at",
        ]
        read_only_fields = fields


# Roles the shop owner may hand out from user management. Clients self-register
# through /auth/register/, so they are never created here.
STAFF_ROLES = (User.Role.APPROVER, User.Role.ADMIN)


class StaffMemberSerializer(serializers.ModelSerializer):
    """A shop-side account as it appears in the owner's user management list."""

    is_approver = serializers.BooleanField(read_only=True)
    is_shop_admin = serializers.BooleanField(read_only=True)
    role_display = serializers.CharField(source="get_role_display", read_only=True)

    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "phone", "role", "role_display",
                  "is_active", "is_staff", "is_superuser", "is_approver", "is_shop_admin",
                  "date_joined", "last_login"]
        read_only_fields = fields


class StaffMemberWriteSerializer(serializers.ModelSerializer):
    """Create / edit an admin or approver account (owner-only endpoints)."""

    role = serializers.ChoiceField(choices=STAFF_ROLES)
    password = serializers.CharField(write_only=True, required=False, allow_blank=False)

    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "phone", "role",
                  "password", "is_active"]

    def validate_email(self, value: str) -> str:
        email = value.strip().lower()
        queryset = User.objects.filter(email__iexact=email)
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return email

    def validate(self, attrs):
        # A new staff account needs a password; on edit it is optional
        # ("leave blank to keep the current one").
        if self.instance is None and not attrs.get("password"):
            raise serializers.ValidationError({"password": "A password is required for a new account."})
        if attrs.get("password"):
            candidate = self.instance or User(**attrs)
            try:
                validate_password(attrs["password"], user=candidate)
            except DjangoValidationError as exc:
                raise serializers.ValidationError({"password": exc.messages})
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = User(**validated_data)
        user.username = validated_data["email"]  # AbstractUser requires a username
        user.set_password(password)
        # Django-admin access follows the owner role; approvers are API-only.
        user.is_staff = user.role == User.Role.ADMIN
        user.email_verified = True
        user.email_verified_at = timezone.now()
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if password:
            instance.set_password(password)
        instance.username = instance.email
        instance.is_staff = instance.role == User.Role.ADMIN or instance.is_superuser
        instance.save()
        return instance


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate_current_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError("Current password is incorrect.")
        return value

    def validate_new_password(self, value):
        validate_password(value, user=self.context["request"].user)
        return value


class EmailTokenObtainPairSerializer(BaseTokenObtainPairSerializer):
    """Email/password login (email is the USERNAME_FIELD)."""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["role"] = user.role
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        self.user.last_login = timezone.now()
        self.user.save(update_fields=["last_login"])
        data["user"] = MeSerializer(self.user).data
        return data
