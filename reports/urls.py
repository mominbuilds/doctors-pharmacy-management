from django.urls import path

from . import views

app_name = "reports"

urlpatterns = [
    path("", views.financial_reports, name="financial_reports"),
]
