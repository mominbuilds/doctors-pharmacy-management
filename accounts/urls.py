from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

app_name = "accounts"

urlpatterns = [
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="accounts/login.html"
        ),
        name="login",
    ),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),

    path("staff/", views.staff_list, name="staff_list"),
    path("staff/create/", views.staff_create, name="staff_create"),
    path("staff/<int:user_id>/edit/", views.staff_edit, name="staff_edit"),
    path(
        "staff/<int:user_id>/credentials/",
        views.staff_credentials,
        name="staff_credentials",
    ),
    path(
        "staff/<int:user_id>/toggle-active/",
        views.staff_toggle_active,
        name="staff_toggle_active",
    ),
    path(
        "account/credentials/",
        views.admin_credentials,
        name="admin_credentials",
    ),
]
