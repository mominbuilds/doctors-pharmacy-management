from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.db import transaction
from django.db.models import Q, Sum, F, ExpressionWrapper, DecimalField, Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.dateparse import parse_date

from accounts.permissions import pharmacy_admin_required
from medicines.models import MedicineUnit
from .forms import SupplierForm, PurchaseForm, PurchaseItemFormSet
from .models import Supplier, Purchase
from .services import post_purchase


@login_required
@pharmacy_admin_required
def supplier_list(request):
    suppliers = Supplier.objects.annotate(
        purchase_count=Count("purchases")
    )

    search_query = request.GET.get("q", "").strip()
    selected_status = request.GET.get("status", "").strip()

    if search_query:
        suppliers = suppliers.filter(
            Q(name__icontains=search_query)
            | Q(contact_person__icontains=search_query)
            | Q(phone__icontains=search_query)
            | Q(email__icontains=search_query)
        )

    if selected_status == "active":
        suppliers = suppliers.filter(is_active=True)
    elif selected_status == "inactive":
        suppliers = suppliers.filter(is_active=False)

    summary = Supplier.objects.aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(is_active=True)),
        inactive=Count("id", filter=Q(is_active=False)),
    )

    return render(request, "purchases/supplier_list.html", {
        "suppliers": suppliers,
        "total_suppliers": summary["total"],
        "active_suppliers": summary["active"],
        "inactive_suppliers": summary["inactive"],
        "search_query": search_query,
        "selected_status": selected_status,
    })

@login_required
@pharmacy_admin_required
def supplier_edit(request, pk=None):
    supplier = get_object_or_404(Supplier, pk=pk) if pk else None
    form = SupplierForm(request.POST or None, instance=supplier)

    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Supplier saved successfully.")
        return redirect("purchases:supplier_list")

    return render(request, "purchases/supplier_form.html", {
        "form": form,
        "supplier": supplier,
    })


@login_required
@pharmacy_admin_required
@require_POST
def supplier_quick_add(request):
    form = SupplierForm(request.POST)

    if form.is_valid():
        supplier = form.save()
        return JsonResponse({
            "success": True,
            "id": supplier.pk,
            "name": supplier.name,
        })

    return JsonResponse({
        "success": False,
        "errors": form.errors.get_json_data(),
    }, status=400)


@login_required
@pharmacy_admin_required
def purchase_list(request):
    purchases = Purchase.objects.select_related(
        "supplier", "created_by"
    ).prefetch_related("items")

    search_query = request.GET.get("q", "").strip()
    selected_status = request.GET.get("status", "").strip()
    date_from = request.GET.get("date_from", "").strip()
    date_to = request.GET.get("date_to", "").strip()

    if search_query:
        purchases = purchases.filter(
            Q(invoice_number__icontains=search_query)
            | Q(supplier__name__icontains=search_query)
        )

    valid_statuses = Purchase.Status.values
    if selected_status in valid_statuses:
        purchases = purchases.filter(status=selected_status)

    parsed_from = parse_date(date_from) if date_from else None
    parsed_to = parse_date(date_to) if date_to else None

    if parsed_from:
        purchases = purchases.filter(purchase_date__gte=parsed_from)

    if parsed_to:
        purchases = purchases.filter(purchase_date__lte=parsed_to)

    total_value = Purchase.objects.aggregate(
        total=Sum(
            ExpressionWrapper(
                F("items__quantity") * F("items__purchase_unit_cost"),
                output_field=DecimalField(max_digits=14, decimal_places=2),
            )
        )
    )["total"] or 0

    summary = Purchase.objects.aggregate(
        total_count=Count("id"),
        posted_count=Count("id", filter=Q(status=Purchase.Status.POSTED)),
        draft_count=Count("id", filter=Q(status=Purchase.Status.DRAFT)),
        cancelled_count=Count("id", filter=Q(status=Purchase.Status.CANCELLED)),
    )

    return render(request, "purchases/purchase_list.html", {
        "purchases": purchases,
        "total_value": total_value,
        "total_count": summary["total_count"],
        "posted_count": summary["posted_count"],
        "draft_count": summary["draft_count"],
        "cancelled_count": summary["cancelled_count"],
        "search_query": search_query,
        "selected_status": selected_status,
        "status_choices": Purchase.Status.choices,
        "date_from": date_from,
        "date_to": date_to,
    })


@login_required
@pharmacy_admin_required
def medicine_units_json(request):
    medicine_id = request.GET.get("medicine_id")

    if not medicine_id or not medicine_id.isdigit():
        return JsonResponse({"units": []})

    units = MedicineUnit.objects.filter(
        medicine_id=medicine_id,
        medicine__is_active=True,
        is_active=True,
    ).order_by("conversion_factor")

    return JsonResponse({
        "units": [
            {
                "id": unit.pk,
                "name": unit.name,
                "conversion_factor": unit.conversion_factor,
            }
            for unit in units
        ]
    })


@login_required
@pharmacy_admin_required
def purchase_create(request):
    purchase = Purchase(created_by=request.user)
    form = PurchaseForm(request.POST or None, instance=purchase)
    formset = PurchaseItemFormSet(
        request.POST or None,
        instance=purchase,
        prefix="items",
    )

    if request.method == "POST" and form.is_valid() and formset.is_valid():
        with transaction.atomic():
            saved_purchase = form.save(commit=False)
            saved_purchase.created_by = request.user
            saved_purchase.save()
            formset.instance = saved_purchase
            formset.save()

        messages.success(request, "Purchase draft created successfully.")
        return redirect("purchases:purchase_detail", pk=saved_purchase.pk)

    return render(request, "purchases/purchase_form.html", {
        "form": form,
        "formset": formset,
        "supplier_form": SupplierForm(),
    })


@login_required
@pharmacy_admin_required
def purchase_detail(request, pk):
    purchase = get_object_or_404(
        Purchase.objects.select_related("supplier").prefetch_related(
            "items__medicine", "items__medicine_unit"
        ),
        pk=pk,
    )

    if request.method == "POST" and request.POST.get("action") == "post":
        try:
            post_purchase(purchase.pk, request.user)
            messages.success(
                request,
                "Purchase posted and stock received successfully."
            )
        except Exception as error:
            messages.error(request, str(error))

        return redirect("purchases:purchase_detail", pk=purchase.pk)

    return render(request, "purchases/purchase_detail.html", {
        "purchase": purchase,
        "items": purchase.items.all(),
    })
