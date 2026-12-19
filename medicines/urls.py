from django.urls import path
from . import views

app_name = "medicines"

urlpatterns = [
    path("inventory/", views.inventory_overview, name="inventory_overview"),
    path("", views.medicine_list, name="medicine_list"),
    path("add/", views.medicine_add, name="medicine_add"),
    path("<int:pk>/edit/", views.medicine_edit, name="medicine_edit"),
    path("categories/", views.category_list, name="category_list"),
    path("categories/<int:pk>/edit/", views.category_edit, name="category_edit"),
    path("stock-ledger/", views.stock_movement_list, name="stock_movement_list"),
]
