from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.permissions import pharmacy_admin_required

from .forms import (
    CategoryForm,
    MedicineForm,
    MedicineUnitFormSet,
    MedicineUnitEditFormSet,
)
from .models import Category, Medicine, MedicineBatch

@login_required
@pharmacy_admin_required
def category_list(request):
    search_query = request.GET.get("q", "").strip()

    categories = Category.objects.all()

    if search_query:
        categories = categories.filter(
            Q(name__icontains=search_query)
            | Q(description__icontains=search_query)
        )

    if request.method == "POST":
        form = CategoryForm(request.POST)

        if form.is_valid():
            category = form.save()
            messages.success(
                request,
                f"{category.name} category was created successfully."
            )
            return redirect("medicines:category_list")
    else:
        form = CategoryForm()

    return render(
        request,
        "medicines/category_list.html",
        {
            "categories": categories,
            "form": form,
            "search_query": search_query,
        },
    )


@login_required
@pharmacy_admin_required
def category_edit(request, pk):
    category = get_object_or_404(Category, pk=pk)

    if request.method == "POST":
        form = CategoryForm(request.POST, instance=category)

        if form.is_valid():
            form.save()
            messages.success(
                request,
                f"{category.name} category was updated successfully."
            )
            return redirect("medicines:category_list")
    else:
        form = CategoryForm(instance=category)

    return render(
        request,
        "medicines/category_edit.html",
        {
            "form": form,
            "category": category,
        },
    )


@login_required
@pharmacy_admin_required
def medicine_list(request):
    search_query = request.GET.get("q", "").strip()
    category_id = request.GET.get("category", "").strip()
    status = request.GET.get("status", "").strip()

    medicines = Medicine.objects.select_related("category").prefetch_related(
        "units"
    )

    if search_query:
        medicines = medicines.filter(
            Q(name__icontains=search_query)
            | Q(generic_name__icontains=search_query)
            | Q(manufacturer__icontains=search_query)
            | Q(barcode__icontains=search_query)
        )

    if category_id.isdigit():
        medicines = medicines.filter(category_id=int(category_id))

    if status == "active":
        medicines = medicines.filter(is_active=True)
    elif status == "inactive":
        medicines = medicines.filter(is_active=False)

    return render(
        request,
        "medicines/medicine_list.html",
        {
            "medicines": medicines,
            "categories": Category.objects.all(),
            "search_query": search_query,
            "selected_category": category_id,
            "selected_status": status,
        },
    )


@login_required
@pharmacy_admin_required
def medicine_add(request):
    if request.method == "POST":
        medicine_form = MedicineForm(request.POST)
        unit_formset = MedicineUnitFormSet(
            request.POST,
            instance=Medicine(),
            prefix="units",
        )

        medicine_valid = medicine_form.is_valid()
        units_valid = unit_formset.is_valid()

        if medicine_valid and units_valid:
            with transaction.atomic():
                medicine = medicine_form.save()
                unit_formset.instance = medicine
                unit_formset.save()

            messages.success(
                request,
                f"{medicine.name} was added successfully."
            )
            return redirect("medicines:medicine_list")
    else:
        medicine_form = MedicineForm()
        unit_formset = MedicineUnitFormSet(
            instance=Medicine(),
            prefix="units",
        )

    return render(
        request,
        "medicines/medicine_add.html",
        {
            "medicine_form": medicine_form,
            "unit_formset": unit_formset,
        },
    )


@login_required
@pharmacy_admin_required
def medicine_edit(request, pk):
    medicine = get_object_or_404(
        Medicine.objects.prefetch_related("units"),
        pk=pk,
    )

    if request.method == "POST":
        medicine_form = MedicineForm(request.POST, instance=medicine)
        unit_formset = MedicineUnitEditFormSet(
            request.POST,
            instance=medicine,
            prefix="units",
        )

        medicine_valid = medicine_form.is_valid()
        units_valid = unit_formset.is_valid()

        if medicine_valid and units_valid:
            with transaction.atomic():
                medicine_form.save()
                unit_formset.save()

            messages.success(
                request,
                f"{medicine.name} was updated successfully."
            )
            return redirect("medicines:medicine_list")
    else:
        medicine_form = MedicineForm(instance=medicine)
        unit_formset = MedicineUnitEditFormSet(
            instance=medicine,
            prefix="units",
        )

    return render(
        request,
        "medicines/medicine_edit.html",
        {
            "medicine": medicine,
            "medicine_form": medicine_form,
            "unit_formset": unit_formset,
        },
    )




@login_required
@pharmacy_admin_required
def stock_movement_list(request):
    from .models import StockMovement

    movements = StockMovement.objects.select_related(
        "medicine", "batch", "created_by"
    )

    search_query = request.GET.get("q", "").strip()
    movement_type = request.GET.get("type", "").strip()
    date_from = request.GET.get("date_from", "").strip()
    date_to = request.GET.get("date_to", "").strip()

    if search_query:
        movements = movements.filter(
            Q(medicine__name__icontains=search_query)
            | Q(batch__batch_number__icontains=search_query)
            | Q(reference__icontains=search_query)
        )

    valid_types = StockMovement.MovementType.values
    if movement_type in valid_types:
        movements = movements.filter(movement_type=movement_type)

    if date_from:
        movements = movements.filter(created_at__date__gte=date_from)

    if date_to:
        movements = movements.filter(created_at__date__lte=date_to)

    return render(
        request,
        "medicines/stock_movement_list.html",
        {
            "movements": movements,
            "movement_types": StockMovement.MovementType.choices,
            "search_query": search_query,
            "selected_type": movement_type,
            "date_from": date_from,
            "date_to": date_to,
        },
    )



@login_required
@pharmacy_admin_required
def inventory_overview(request):
    today = timezone.localdate()
    near_expiry_date = today + timedelta(days=30)

    medicines = Medicine.objects.filter(is_active=True).prefetch_related(
        "batches"
    )

    low_stock_medicines = []
    medicines_in_stock = 0

    for medicine in medicines:
        batches = [
            batch
            for batch in medicine.batches.all()
            if batch.quantity_in_base_units > 0
        ]

        sellable_stock = sum(
            batch.quantity_in_base_units
            for batch in batches
            if batch.expiry_date >= today
        )

        if sellable_stock > 0:
            medicines_in_stock += 1

        if 0 < sellable_stock <= 5:
            low_stock_medicines.append({
                "medicine": medicine,
                "stock": sellable_stock,
                "minimum": 5,
                "shortage": 5 - sellable_stock,
            })

    batches = MedicineBatch.objects.select_related(
        "medicine"
    ).filter(quantity_in_base_units__gt=0)

    search_query = request.GET.get("q", "").strip()
    expiry_status = request.GET.get("status", "").strip()

    if search_query:
        batches = batches.filter(
            Q(medicine__name__icontains=search_query)
            | Q(medicine__generic_name__icontains=search_query)
            | Q(batch_number__icontains=search_query)
        )

    if expiry_status == "expired":
        batches = batches.filter(expiry_date__lt=today)
    elif expiry_status == "near":
        batches = batches.filter(
            expiry_date__gte=today,
            expiry_date__lte=near_expiry_date,
        )
    elif expiry_status == "available":
        batches = batches.filter(expiry_date__gt=near_expiry_date)

    batches = batches.order_by("expiry_date", "medicine__name")

    all_positive_batches = MedicineBatch.objects.filter(
        quantity_in_base_units__gt=0
    )

    context = {
        "today": today,
        "active_medicine_count": medicines.count(),
        "medicines_in_stock": medicines_in_stock,
        "low_stock_medicines": low_stock_medicines,
        "low_stock_count": len(low_stock_medicines),
        "near_expiry_count": all_positive_batches.filter(
            expiry_date__gte=today,
            expiry_date__lte=near_expiry_date,
        ).count(),
        "expired_count": all_positive_batches.filter(
            expiry_date__lt=today
        ).count(),
        "sellable_batch_count": all_positive_batches.filter(
            expiry_date__gte=today
        ).count(),
        "batches": batches,
        "search_query": search_query,
        "selected_status": expiry_status,
    }

    return render(
        request,
        "medicines/inventory_overview.html",
        context,
    )
