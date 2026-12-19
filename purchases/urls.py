from django.urls import path
from . import views

app_name = "purchases"

urlpatterns = [
    path("", views.purchase_list, name="purchase_list"),
    path("new/", views.purchase_create, name="purchase_create"),
    path("medicine-units/", views.medicine_units_json, name="medicine_units_json"),
    path("<int:pk>/", views.purchase_detail, name="purchase_detail"),
    path("suppliers/", views.supplier_list, name="supplier_list"),
    path("suppliers/add/", views.supplier_edit, name="supplier_add"),
    path("suppliers/quick-add/", views.supplier_quick_add, name="supplier_quick_add"),
    path("suppliers/<int:pk>/edit/", views.supplier_edit, name="supplier_edit"),
]
