from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from medicines.models import Medicine, MedicineUnit, MedicineBatch, StockMovement
from .models import Sale, SaleItem, SaleBatchAllocation, Payment


MONEY = Decimal("0.01")


def _decimal(value, field_name):
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError(f"Invalid {field_name}.")

    if not amount.is_finite():
        raise ValidationError(f"Invalid {field_name}.")

    return amount


def _positive_integer(value, field_name):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{field_name} must be a whole number.")

    if isinstance(value, bool) or str(number) != str(value).strip() or number < 1:
        raise ValidationError(f"{field_name} must be a positive whole number.")

    return number


@transaction.atomic
def create_sale(*, user, items, discount=Decimal("0.00"),
                customer_name="", customer_phone="", notes="",
                payments=None):
    if not user.is_authenticated:
        raise ValidationError("You must be logged in to create a sale.")

    if not (user.is_pharmacy_admin or user.is_pharmacy_staff):
        raise ValidationError("Your account cannot generate pharmacy bills.")

    if not isinstance(items, (list, tuple)) or not items:
        raise ValidationError("Add at least one medicine to the bill.")

    prepared_items = []

    for entry in items:
        try:
            medicine_id = _positive_integer(entry.get("medicine_id"), "Medicine")
            unit_id = _positive_integer(entry.get("unit_id"), "Packaging unit")
            quantity = _positive_integer(entry.get("quantity"), "Quantity")
        except AttributeError:
            raise ValidationError("Invalid medicine entry.")

        try:
            unit = MedicineUnit.objects.select_related("medicine").get(
                pk=unit_id,
                medicine_id=medicine_id,
                is_active=True,
                medicine__is_active=True,
            )
        except MedicineUnit.DoesNotExist:
            raise ValidationError("A selected medicine or packaging unit is unavailable.")

        if unit.selling_price < 0:
            raise ValidationError(f"{unit.medicine.name} has an invalid selling price.")

        base_quantity = quantity * unit.conversion_factor
        line_total = (unit.selling_price * quantity).quantize(MONEY)

        prepared_items.append({
            "medicine": unit.medicine,
            "unit": unit,
            "quantity": quantity,
            "base_quantity": base_quantity,
            "line_total": line_total,
        })

    subtotal = sum(
        (entry["line_total"] for entry in prepared_items),
        Decimal("0.00"),
    ).quantize(MONEY)

    discount = _decimal(discount, "discount").quantize(MONEY)

    if discount < 0 or discount > subtotal:
        raise ValidationError("Discount must be between zero and the bill subtotal.")

    total_amount = (subtotal - discount).quantize(MONEY)

    payment_entries = []
    payment_total = Decimal("0.00")

    for entry in payments or []:
        try:
            method = entry.get("method", Payment.Method.CASH)
            amount = _decimal(entry.get("amount"), "payment amount").quantize(MONEY)
            reference = str(entry.get("reference_number", "")).strip()
            payment_notes = str(entry.get("notes", "")).strip()
        except AttributeError:
            raise ValidationError("Invalid payment entry.")

        if method not in Payment.Method.values:
            raise ValidationError("Select a valid payment method.")

        if amount <= 0:
            raise ValidationError("Payment amounts must be greater than zero.")

        payment_total += amount
        payment_entries.append({
            "method": method,
            "amount": amount,
            "reference_number": reference,
            "notes": payment_notes,
        })

    if payment_total > total_amount:
        raise ValidationError("Payments cannot exceed the invoice total.")

    today = timezone.localdate()

    sale = Sale.objects.create(
        invoice_number=(
            f"INV-{today:%Y%m%d}-{uuid4().hex[:8].upper()}"
        ),
        customer_name=str(customer_name).strip(),
        customer_phone=str(customer_phone).strip(),
        subtotal=subtotal,
        discount=discount,
        total_amount=total_amount,
        notes=str(notes).strip(),
        created_by=user,
    )

    for entry in prepared_items:
        medicine = entry["medicine"]
        unit = entry["unit"]
        required_quantity = entry["base_quantity"]

        sale_item = SaleItem.objects.create(
            sale=sale,
            medicine=medicine,
            medicine_unit=unit,
            medicine_name=str(medicine),
            unit_name=unit.name,
            quantity=entry["quantity"],
            conversion_factor=unit.conversion_factor,
            quantity_in_base_units=required_quantity,
            unit_price=unit.selling_price,
            line_total=entry["line_total"],
        )

        batches = list(
            MedicineBatch.objects.select_for_update().filter(
                medicine=medicine,
                quantity_in_base_units__gt=0,
                expiry_date__gte=today,
            ).order_by("expiry_date", "created_at", "id")
        )

        available_quantity = sum(
            batch.quantity_in_base_units for batch in batches
        )

        if available_quantity < required_quantity:
            raise ValidationError(
                f"Insufficient unexpired stock for {medicine.name}. "
                f"Available: {available_quantity} base units; "
                f"required: {required_quantity}."
            )

        remaining = required_quantity

        for batch in batches:
            if remaining == 0:
                break

            allocated_quantity = min(
                batch.quantity_in_base_units,
                remaining,
            )

            cost_per_unit = batch.purchase_cost_per_base_unit
            allocation_cost = (
                cost_per_unit * allocated_quantity
            ).quantize(MONEY, rounding=ROUND_HALF_UP)

            # Deduct stock only if the batch still contains enough units.
            # This protects against concurrent checkout requests, including
            # database backends where select_for_update() is ineffective.
            updated = MedicineBatch.objects.filter(
                pk=batch.pk,
                quantity_in_base_units__gte=allocated_quantity,
            ).update(
                quantity_in_base_units=F("quantity_in_base_units") - allocated_quantity
            )

            if updated != 1:
                raise ValidationError(
                    f"Stock for {medicine.name}, batch {batch.batch_number}, "
                    "changed during checkout. Please retry the bill."
                )

            allocation = SaleBatchAllocation.objects.create(
                sale_item=sale_item,
                batch=batch,
                quantity_in_base_units=allocated_quantity,
                purchase_cost_per_base_unit=cost_per_unit,
                total_cost=allocation_cost,
            )

            StockMovement.objects.create(
                medicine=medicine,
                batch=batch,
                movement_type=StockMovement.MovementType.SALE,
                quantity=allocated_quantity,
                reference=f"Sale {sale.invoice_number}",
                reference_key=f"sale-allocation-{allocation.pk}",
                notes="Stock deducted through pharmacy checkout.",
                created_by=user,
            )

            remaining -= allocated_quantity

    for entry in payment_entries:
        Payment.objects.create(
            sale=sale,
            method=entry["method"],
            amount=entry["amount"],
            reference_number=entry["reference_number"],
            notes=entry["notes"],
            received_by=user,
        )

    return sale



@transaction.atomic
def record_payment(*, user, sale_id, method, amount,
                   reference_number="", notes=""):
    if not user.is_authenticated:
        raise ValidationError("You must be logged in to record a payment.")

    if not (user.is_pharmacy_admin or user.is_pharmacy_staff):
        raise ValidationError("Your account cannot record pharmacy payments.")

    try:
        sale = Sale.objects.select_for_update().get(pk=sale_id)
    except Sale.DoesNotExist:
        raise ValidationError("Invoice not found.")

    if not user.is_pharmacy_admin and sale.created_by_id != user.pk:
        raise ValidationError("You cannot record payments for another user's invoice.")

    if sale.status != Sale.Status.COMPLETED:
        raise ValidationError("Payments can only be recorded for completed invoices.")

    if method not in Payment.Method.values:
        raise ValidationError("Select a valid payment method.")

    amount = _decimal(amount, "payment amount").quantize(MONEY)

    if amount <= 0:
        raise ValidationError("Payment amount must be greater than zero.")

    reference_number = str(reference_number).strip()
    notes = str(notes).strip()

    if len(reference_number) > 100:
        raise ValidationError("Reference number cannot exceed 100 characters.")

    if len(notes) > 250:
        raise ValidationError("Payment notes cannot exceed 250 characters.")

    balance_due = sale.balance_due

    if balance_due <= 0:
        raise ValidationError("This invoice is already fully paid.")

    if amount > balance_due:
        raise ValidationError(
            f"Payment cannot exceed the outstanding balance of Rs. {balance_due:.2f}."
        )

    return Payment.objects.create(
        sale=sale,
        method=method,
        amount=amount,
        reference_number=reference_number,
        notes=notes,
        received_by=user,
    )
