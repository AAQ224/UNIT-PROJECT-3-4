from django.urls import path

from . import views, demo_payment_views, event_payment_views

app_name = "bookings"

urlpatterns = [
    path("event/<int:pk>/demo-payment/", event_payment_views.checkout, name="event_payment"),
    path("event-payment-receipt/<int:pk>/", event_payment_views.receipt, name="event_payment_receipt"),
    path("<int:pk>/demo-payment/", demo_payment_views.checkout, name="demo_payment"),
    path("", views.booking_list, name="list"),
    path("submit/<int:pk>/", views.submit, name="submit"),
    path("<int:pk>/", views.booking_detail, name="detail"),
    path("<int:pk>/cancel/", views.booking_cancel, name="cancel"),
]