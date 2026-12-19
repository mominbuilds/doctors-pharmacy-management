from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("accounts.urls")),
    path("medicines/", include("medicines.urls")),
    path("purchases/", include("purchases.urls")),
    path("billing/", include("billing.urls")),
    path("reports/", include("reports.urls")),
]
