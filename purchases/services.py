from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from medicines.models import MedicineBatch, StockMovement
from .models import Purchase


@transaction.atomic
def post_purchase(purchase_id, user):
    purchase = Purchase.objects.select_for_update().get(pk=purchase_id)

    if not user.is_pharmacy_admin:
        raise ValidationError("Only pharmacy administrators can post purchases.")

    if purchase.status != Purchase.Status.DRAFT:
        raise ValidationError("Only draft purchases can be posted.")

    if not purchase.supplier.is_active:
        raise ValidationError("This supplier is inactive.")

    items = list(purchase.items.select_related(
        "medicine", "medicine_unit"
    ).all())

    if not items:
        raise ValidationError("A purchase must contain at least one item.")

    today = timezone.localdate()

    for item in items:
        if item.inventory_batch_id:
            raise ValidationError("An item already has an inventory batch.")

        if not item.medicine.is_active:
            raise ValidationError(f"{item.medicine.name} is inactive.")

        if not item.medicine_unit.is_active:
            raise ValidationError(
                f"The selected packaging unit for {item.medicine.name} is inactive."
            )

        if item.medicine_unit.medicine_id != item.medicine_id:
            raise ValidationError(
                "A packaging unit does not belong to its selected medicine."
            )

        if item.quantity < 1:
            raise ValidationError("Purchase quantities must be positive.")

        if item.expiry_date <= today:
            raise ValidationError(
                f"{item.medicine.name}, batch {item.batch_number}, is expired or expiring today."
            )

        if item.manufacturing_date and item.manufacturing_date >= item.expiry_date:
            raise ValidationError("Manufacturing date must be before expiry date.")

        cost_per_base_unit = item.cost_per_base_unit.quantize(
            Decimal("0.000001"),
            rounding=ROUND_HALF_UP
        )

        batch = MedicineBatch.objects.create(
            medicine=item.medicine,
            batch_number=item.batch_number,
            manufacturing_date=item.manufacturing_date,
            expiry_date=item.expiry_date,
            quantity_in_base_units=item.quantity_in_base_units,
            purchase_cost_per_base_unit=cost_per_base_unit,
        )

        item.inventory_batch = batch
        item.save(update_fields=["inventory_batch"])

        StockMovement.objects.get_or_create(
            reference_key=f"purchase-item-{item.pk}",
            defaults={
                "medicine": item.medicine,
                "batch": batch,
                "movement_type": StockMovement.MovementType.PURCHASE,
                "quantity": item.quantity_in_base_units,
                "reference": f"Purchase #{purchase.pk}",
                "notes": "Stock received through supplier purchase.",
                "created_by": user,
            }
        )

    purchase.status = Purchase.Status.POSTED
    purchase.posted_at = timezone.now()
    purchase.save(update_fields=["status", "posted_at", "updated_at"])

    return purchase
