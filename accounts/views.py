from django.contrib import messages
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import StaffCreateForm, StaffDetailsForm, CredentialChangeForm
from .permissions import pharmacy_admin_required


User = get_user_model()


@login_required
def dashboard(request):
    user = request.user

    if user.is_pharmacy_admin:
        from medicines.models import Category, Medicine

        active_medicines = Medicine.objects.filter(
            is_active=True
        ).order_by("name").prefetch_related("units")

        categories = Category.objects.filter(
            is_active=True
        ).order_by("name").prefetch_related(
            Prefetch(
                "medicines",
                queryset=active_medicines,
                to_attr="dashboard_medicines",
            )
        )

        context = {
            "dashboard_categories": categories,
            "dashboard_category_count": categories.count(),
            "dashboard_medicine_count": Medicine.objects.filter(
                is_active=True
            ).count(),
            "dashboard_recent_medicines": Medicine.objects.filter(
                is_active=True
            ).select_related("category").prefetch_related(
                "units"
            ).order_by("-created_at", "-id")[:6],
        }

        return render(
            request,
            "accounts/admin_dashboard.html",
            context,
        )

    if user.is_pharmacy_staff:
        return render(request, "accounts/staff_dashboard.html")

    raise PermissionDenied("Your account does not have an authorized pharmacy role.")


@login_required
@pharmacy_admin_required
def staff_list(request):
    staff_members = User.objects.filter(
        role=User.Roles.STAFF
    ).order_by("username")

    return render(
        request,
        "accounts/staff_list.html",
        {"staff_members": staff_members},
    )


@login_required
@pharmacy_admin_required
def staff_create(request):
    form = StaffCreateForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Staff account created successfully.")
        return redirect("accounts:staff_list")

    return render(
        request,
        "accounts/staff_form.html",
        {"form": form, "page_title": "Create Staff Account"},
    )


@login_required
@pharmacy_admin_required
def staff_edit(request, user_id):
    staff_member = get_object_or_404(
        User,
        pk=user_id,
        role=User.Roles.STAFF,
    )
    form = StaffDetailsForm(
        request.POST or None,
        instance=staff_member,
    )

    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Staff details updated successfully.")
        return redirect("accounts:staff_list")

    return render(
        request,
        "accounts/staff_form.html",
        {
            "form": form,
            "page_title": "Edit Staff Details",
            "staff_member": staff_member,
        },
    )


@login_required
@pharmacy_admin_required
def staff_credentials(request, user_id):
    staff_member = get_object_or_404(
        User,
        pk=user_id,
        role=User.Roles.STAFF,
    )
    form = CredentialChangeForm(
        request.POST or None,
        target_user=staff_member,
        admin_user=request.user,
    )

    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(
            request,
            "Staff username/password updated successfully.",
        )
        return redirect("accounts:staff_list")

    return render(
        request,
        "accounts/credential_form.html",
        {
            "form": form,
            "page_title": "Change Staff Login Credentials",
            "target_user": staff_member,
        },
    )


@login_required
@pharmacy_admin_required
def admin_credentials(request):
    form = CredentialChangeForm(
        request.POST or None,
        target_user=request.user,
        admin_user=request.user,
    )

    if request.method == "POST" and form.is_valid():
        password_was_changed = bool(form.cleaned_data.get("new_password1"))
        form.save()

        if password_was_changed:
            update_session_auth_hash(request, request.user)

        messages.success(request, "Your login credentials were updated.")
        return redirect("accounts:dashboard")

    return render(
        request,
        "accounts/credential_form.html",
        {
            "form": form,
            "page_title": "Change Admin Login Credentials",
            "target_user": request.user,
        },
    )


@login_required
@pharmacy_admin_required
@require_POST
def staff_toggle_active(request, user_id):
    staff_member = get_object_or_404(
        User,
        pk=user_id,
        role=User.Roles.STAFF,
    )
    staff_member.is_active = not staff_member.is_active
    staff_member.save(update_fields=["is_active"])

    status = "activated" if staff_member.is_active else "deactivated"
    messages.success(request, f"Staff account {status} successfully.")
    return redirect("accounts:staff_list")
