from django.urls import path
from . import views

app_name = "billing"

urlpatterns = [
    path("", views.checkout, name="checkout"),
    path("medicine-search/", views.medicine_search, name="medicine_search"),
    path("create/", views.checkout_create, name="checkout_create"),
    path("invoice/<int:pk>/", views.invoice_detail, name="invoice_detail"),
    path(
        "invoice/<int:pk>/record-payment/",
        views.record_payment_view,
        name="record_payment",
    ),
]
