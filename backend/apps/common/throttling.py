"""Scoped DRF throttles for expensive and abuse-sensitive endpoints."""
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class ScopedAnonRateThrottle(AnonRateThrottle):
    scope = "anonymous"


class ScopedUserRateThrottle(UserRateThrottle):
    scope = "user"


class CheckoutThrottle(ScopedUserRateThrottle):
    scope = "checkout"


class TrackingThrottle(ScopedUserRateThrottle):
    scope = "tracking"


class UploadThrottle(ScopedUserRateThrottle):
    scope = "upload"


class PreviewThrottle(ScopedUserRateThrottle):
    scope = "preview"


class AuthThrottle(ScopedAnonRateThrottle):
    scope = "auth"
