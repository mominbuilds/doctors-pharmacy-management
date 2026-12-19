import json

from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from medicines.models import Medicine
from .models import Sale, Payment
from .services import create_sale, record_payment as record_sale_payment


def _billing_user(user):
    return (
        user.is_authenticated
        and (user.is_pharmacy_admin or user.is_pharmacy_staff)
    )


@login_required
@require_GET
def checkout(request):
    if not _billing_user(request.user):
        return JsonResponse({"error": "Access denied."}, status=403)

    return render(request, "billing/checkout.html")


@login_required
@require_GET
def medicine_search(request):
    if not _billing_user(request.user):
        return JsonResponse(
            {"error": "You are not authorized to generate bills."},
            status=403,
        )

    query = request.GET.get("q", "").strip()

    if len(query) < 2:
        return JsonResponse({"results": []})

    today = timezone.localdate()

    medicines = (
        Medicine.objects.filter(is_active=True)
        .filter(
            Q(name__icontains=query)
            | Q(generic_name__icontains=query)
            | Q(barcode__icontains=query)
        )
        .prefetch_related("units")
        .annotate(
            available_stock=Sum(
                "batches__quantity_in_base_units",
                filter=Q(
                    batches__expiry_date__gte=today,
                    batches__quantity_in_base_units__gt=0,
                ),
            )
        )
        .order_by("name")[:20]
    )

    results = []

    for medicine in medicines:
        units = [
            {
                "id": unit.id,
                "name": unit.name,
                "conversion_factor": unit.conversion_factor,
                "selling_price": str(unit.selling_price),
            }
            for unit in medicine.units.all()
            if unit.is_active
        ]

        if not units:
            continue

        results.append({
            "id": medicine.id,
            "name": medicine.name,
            "generic_name": medicine.generic_name,
            "strength": medicine.strength,
            "dosage_form": medicine.dosage_form,
            "barcode": medicine.barcode,
            "available_stock": medicine.available_stock or 0,
            "units": units,
        })

    return JsonResponse({"results": results})


@login_required
@require_POST
def checkout_create(request):
    if not _billing_user(request.user):
        return JsonResponse({"error": "Access denied."}, status=403)

    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid request data."}, status=400)

    if not isinstance(data, dict):
        return JsonResponse({"error": "Invalid checkout data."}, status=400)

    items = data.get("items")
    payments = data.get("payments", [])

    if not isinstance(items, list) or not items:
        return JsonResponse(
            {"error": "Add at least one medicine to the bill."},
            status=400,
        )

    if not all(isinstance(item, dict) for item in items):
        return JsonResponse(
            {"error": "Invalid medicine information in the bill."},
            status=400,
        )

    if not isinstance(payments, list):
        return JsonResponse(
            {"error": "Invalid payment information."},
            status=400,
        )

    if not all(isinstance(payment, dict) for payment in payments):
        return JsonResponse(
            {"error": "Invalid payment entry."},
            status=400,
        )

    try:
        sale = create_sale(
            user=request.user,
            items=items,
            discount=data.get("discount", "0.00"),
            customer_name=data.get("customer_name", ""),
            customer_phone=data.get("customer_phone", ""),
            notes=data.get("notes", ""),
            payments=payments,
        )
    except ValidationError as exc:
        return JsonResponse(
            {"error": " ".join(exc.messages)},
            status=400,
        )

    return JsonResponse({
        "success": True,
        "invoice_number": sale.invoice_number,
        "invoice_url": reverse("billing:invoice_detail", kwargs={"pk": sale.pk}),
        "total_amount": str(sale.total_amount),
        "amount_paid": str(sale.amount_paid),
        "balance_due": str(sale.balance_due),
    }, status=201)


@login_required
@require_GET
def invoice_detail(request, pk):
    if not _billing_user(request.user):
        return JsonResponse({"error": "Access denied."}, status=403)

    sale = get_object_or_404(
        Sale.objects.prefetch_related(
            "items__batch_allocations",
            "payments",
        ),
        pk=pk,
    )

    if not request.user.is_pharmacy_admin and sale.created_by_id != request.user.pk:
        return JsonResponse(
            {"error": "You cannot access another user's invoice."},
            status=403,
        )

    return render(
        request,
        "billing/invoice_detail.html",
        {
            "sale": sale,
            "payment_methods": Payment.Method.choices,
            "payment_success": request.GET.get("payment") == "recorded",
        },
    )



@login_required
@require_POST
def record_payment_view(request, pk):
    if not _billing_user(request.user):
        return JsonResponse({"error": "Access denied."}, status=403)

    sale = get_object_or_404(Sale, pk=pk)

    if not request.user.is_pharmacy_admin and sale.created_by_id != request.user.pk:
        return JsonResponse(
            {"error": "You cannot record payments for another user's invoice."},
            status=403,
        )

    try:
        record_sale_payment(
            user=request.user,
            sale_id=sale.pk,
            method=request.POST.get("method", ""),
            amount=request.POST.get("amount", ""),
            reference_number=request.POST.get("reference_number", ""),
            notes=request.POST.get("notes", ""),
        )
    except ValidationError as exc:
        sale = Sale.objects.prefetch_related("items", "payments").get(pk=pk)
        return render(
            request,
            "billing/invoice_detail.html",
            {
                "sale": sale,
                "payment_methods": Payment.Method.choices,
                "payment_error": " ".join(exc.messages),
            },
            status=400,
        )

    return redirect(
        f"{reverse('billing:invoice_detail', kwargs={'pk': sale.pk})}?payment=recorded"
    )
