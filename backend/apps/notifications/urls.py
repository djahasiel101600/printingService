from django.urls import path

from .views import NotificationListView, NotificationMarkReadView

urlpatterns = [
    # Staff bell feed. Declared in its own app so any surface (orders, pricing,
    # staff) can add alerts without the orders app owning the API.
    path("notifications/", NotificationListView.as_view(), name="notifications-list"),
    path("notifications/read/", NotificationMarkReadView.as_view(), name="notifications-read"),
]
