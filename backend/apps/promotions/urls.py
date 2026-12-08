from django.urls import path

from .views import (
    ActivePromotionsView,
    AdminPromotionCodeDetailView,
    AdminPromotionCodeListCreateView,
    AdminPromotionCriteriaView,
    AdminPromotionDetailView,
    AdminPromotionListCreateView,
    AdminPromotionRedemptionsView,
    PromotionDetailView,
    PromotionEventView,
)

urlpatterns = [
    path("promotions/active/", ActivePromotionsView.as_view(), name="promotion-active-list"),
    path("promotions/<str:slug>/events/", PromotionEventView.as_view(), name="promotion-event"),
    path("promotions/<str:slug>/", PromotionDetailView.as_view(), name="promotion-detail"),
    path("admin/promotions/", AdminPromotionListCreateView.as_view(), name="admin-promotion-list"),
    path("admin/promotions/redemptions/", AdminPromotionRedemptionsView.as_view(), name="admin-promotion-redemptions"),
    # The capture name has to match the keyword `AdminPromotionCodeListCreateView`
    # declares (`promotion_pk`); a mismatch raises TypeError inside dispatch, which
    # the exception handler reports to admins as a generic 500 instead of an error
    # they can act on.
    path("admin/promotions/<int:promotion_pk>/codes/", AdminPromotionCodeListCreateView.as_view(), name="admin-promotion-codes"),
    path("admin/promotions/<int:pk>/criteria/", AdminPromotionCriteriaView.as_view(), name="admin-promotion-criteria"),
    path("admin/promotions/codes/<int:pk>/", AdminPromotionCodeDetailView.as_view(), name="admin-promotion-code-detail"),
    path("admin/promotions/<int:pk>/", AdminPromotionDetailView.as_view(), name="admin-promotion-detail"),
]
