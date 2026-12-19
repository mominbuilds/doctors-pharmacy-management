from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class Supplier(models.Model):
    name = models.CharField(max_length=200, unique=True)
    contact_person = models.CharField(max_length=150, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Purchase(models.Model):

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        POSTED = "POSTED", "Posted"
        CANCELLED = "CANCELLED", "Cancelled"

    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        related_name="purchases"
    )
    invoice_number = models.CharField(max_length=100, blank=True)
    purchase_date = models.DateField(default=timezone.localdate)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.DRAFT
    )
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="recorded_purchases"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    posted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-purchase_date", "-created_at"]

    def __str__(self):
        return f"Purchase #{self.pk} - {self.supplier.name}"

    @property
    def total_amount(self):
        return sum(
            (item.line_total for item in self.items.all()),
            start=0
        )


class PurchaseItem(models.Model):
    purchase = models.ForeignKey(
        Purchase,
        on_delete=models.PROTECT,
        related_name="items"
    )
    medicine = models.ForeignKey(
        "medicines.Medicine",
        on_delete=models.PROTECT,
        related_name="purchase_items"
    )
    medicine_unit = models.ForeignKey(
        "medicines.MedicineUnit",
        on_delete=models.PROTECT,
        related_name="purchase_items"
    )
    quantity = models.PositiveIntegerField(
        validators=[MinValueValidator(1)]
    )
    purchase_unit_cost = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0)]
    )
    batch_number = models.CharField(max_length=100)
    manufacturing_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField()

    inventory_batch = models.OneToOneField(
        "medicines.MedicineBatch",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="purchase_item"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.medicine} - {self.batch_number}"

    @property
    def quantity_in_base_units(self):
        return self.quantity * self.medicine_unit.conversion_factor

    @property
    def cost_per_base_unit(self):
        return (
            self.purchase_unit_cost /
            self.medicine_unit.conversion_factor
        )

    @property
    def line_total(self):
        return self.quantity * self.purchase_unit_cost
