from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class Sale(models.Model):

    class Status(models.TextChoices):
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    invoice_number = models.CharField(max_length=30, unique=True)

    customer_name = models.CharField(max_length=150, blank=True)
    customer_phone = models.CharField(max_length=30, blank=True)

    sold_at = models.DateTimeField(default=timezone.now)

    subtotal = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    discount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    total_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.COMPLETED,
    )

    notes = models.TextField(blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="pharmacy_sales",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-sold_at", "-id"]
        indexes = [
            models.Index(fields=["sold_at"]),
            models.Index(fields=["status", "sold_at"]),
        ]

    @property
    def amount_paid(self):
        return self.payments.aggregate(
            total=models.Sum("amount")
        )["total"] or Decimal("0.00")

    @property
    def balance_due(self):
        return max(self.total_amount - self.amount_paid, Decimal("0.00"))

    @property
    def total_cost(self):
        return sum(
            (item.total_cost for item in self.items.all()),
            Decimal("0.00"),
        )

    @property
    def gross_profit(self):
        return self.total_amount - self.total_cost

    def __str__(self):
        return self.invoice_number


class SaleItem(models.Model):
    sale = models.ForeignKey(
        Sale,
        on_delete=models.PROTECT,
        related_name="items",
    )

    medicine = models.ForeignKey(
        "medicines.Medicine",
        on_delete=models.PROTECT,
        related_name="sale_items",
    )

    medicine_unit = models.ForeignKey(
        "medicines.MedicineUnit",
        on_delete=models.PROTECT,
        related_name="sale_items",
    )

    medicine_name = models.CharField(max_length=250)
    unit_name = models.CharField(max_length=50)

    quantity = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
    )

    conversion_factor = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
    )

    quantity_in_base_units = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
    )

    unit_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    line_total = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="sale_item_quantity_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(conversion_factor__gt=0),
                name="sale_item_conversion_positive",
            ),
        ]

    @property
    def total_cost(self):
        return sum(
            (allocation.total_cost for allocation in self.batch_allocations.all()),
            Decimal("0.00"),
        )

    @property
    def gross_profit(self):
        return self.line_total - self.total_cost

    def __str__(self):
        return f"{self.medicine_name} - {self.quantity} {self.unit_name}"


class SaleBatchAllocation(models.Model):
    sale_item = models.ForeignKey(
        SaleItem,
        on_delete=models.PROTECT,
        related_name="batch_allocations",
    )

    batch = models.ForeignKey(
        "medicines.MedicineBatch",
        on_delete=models.PROTECT,
        related_name="sale_allocations",
    )

    quantity_in_base_units = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
    )

    purchase_cost_per_base_unit = models.DecimalField(
        max_digits=18,
        decimal_places=6,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    total_cost = models.DecimalField(
        max_digits=16,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity_in_base_units__gt=0),
                name="sale_allocation_quantity_positive",
            ),
        ]

    def __str__(self):
        return (
            f"{self.sale_item.medicine_name} - "
            f"Batch {self.batch.batch_number}"
        )


class Payment(models.Model):

    class Method(models.TextChoices):
        CASH = "CASH", "Cash"
        BANK = "BANK", "Bank Transfer"
        JAZZCASH = "JAZZCASH", "JazzCash"
        EASYPAISA = "EASYPAISA", "EasyPaisa"
        RAAST = "RAAST", "Raast"
        OTHER = "OTHER", "Other"

    sale = models.ForeignKey(
        Sale,
        on_delete=models.PROTECT,
        related_name="payments",
    )

    method = models.CharField(
        max_length=12,
        choices=Method.choices,
        default=Method.CASH,
    )

    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )

    reference_number = models.CharField(max_length=100, blank=True)
    notes = models.CharField(max_length=250, blank=True)

    received_at = models.DateTimeField(default=timezone.now)

    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="pharmacy_payments_received",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["received_at", "id"]
        indexes = [
            models.Index(fields=["received_at"]),
            models.Index(fields=["method", "received_at"]),
        ]

    def __str__(self):
        return f"{self.sale.invoice_number} - Rs. {self.amount}"
