from django.db import models
from django.core.validators import MinValueValidator
from django.core.exceptions import ValidationError


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "Categories"

    def __str__(self):
        return self.name


class Medicine(models.Model):
    name = models.CharField(max_length=200)
    generic_name = models.CharField(max_length=200, blank=True)
    strength = models.CharField(max_length=100, blank=True)
    dosage_form = models.CharField(max_length=100, blank=True)
    manufacturer = models.CharField(max_length=200, blank=True)

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="medicines"
    )

    barcode = models.CharField(
        max_length=100,
        blank=True,
        db_index=True
    )

    minimum_stock_level = models.PositiveIntegerField(
        default=0,
        help_text="Minimum stock quantity, measured in the medicine's base unit."
    )

    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} {self.strength}".strip()


class MedicineUnit(models.Model):
    medicine = models.ForeignKey(
        Medicine,
        on_delete=models.CASCADE,
        related_name="units"
    )

    name = models.CharField(max_length=50)

    # Number of base units contained in this unit.
    # Example: 1 tablet = 1, 1 strip = 10, 1 box = 100.
    conversion_factor = models.PositiveIntegerField(
        validators=[MinValueValidator(1)]
    )

    # Admin-configured selling price for this particular unit.
    selling_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)]
    )

    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["conversion_factor"]
        constraints = [
            models.UniqueConstraint(
                fields=["medicine", "name"],
                name="unique_medicine_unit_name"
            )
        ]

    def clean(self):
        if self.conversion_factor == 1 and self.medicine_id:
            existing = MedicineUnit.objects.filter(
                medicine_id=self.medicine_id,
                conversion_factor=1
            )
            if self.pk:
                existing = existing.exclude(pk=self.pk)

            if existing.exists():
                raise ValidationError(
                    "A medicine can have only one base unit."
                )

    @property
    def is_base_unit(self):
        return self.conversion_factor == 1

    def __str__(self):
        return f"{self.medicine.name} - {self.name}"


class MedicineBatch(models.Model):
    medicine = models.ForeignKey(
        Medicine,
        on_delete=models.PROTECT,
        related_name="batches"
    )

    batch_number = models.CharField(max_length=100)
    manufacturing_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField()

    # Current inventory, always measured in the medicine's base unit.
    quantity_in_base_units = models.PositiveIntegerField(default=0)

    # Purchase cost of one base unit for this particular batch.
    purchase_cost_per_base_unit = models.DecimalField(
        max_digits=18,
        decimal_places=6,
        default=0,
        validators=[MinValueValidator(0)]
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["expiry_date"]

    def __str__(self):
        return f"{self.medicine.name} - {self.batch_number}"

class StockMovement(models.Model):

    class MovementType(models.TextChoices):
        PURCHASE = "PURCHASE", "Purchase Received"
        SALE = "SALE", "Sale"
        RETURN = "RETURN", "Customer Return"
        ADJUSTMENT_IN = "ADJUSTMENT_IN", "Stock Adjustment In"
        ADJUSTMENT_OUT = "ADJUSTMENT_OUT", "Stock Adjustment Out"

    medicine = models.ForeignKey(
        Medicine,
        on_delete=models.PROTECT,
        related_name="stock_movements"
    )

    batch = models.ForeignKey(
        MedicineBatch,
        on_delete=models.PROTECT,
        related_name="stock_movements"
    )

    movement_type = models.CharField(
        max_length=20,
        choices=MovementType.choices
    )

    # Always recorded in the medicine's base unit.
    quantity = models.PositiveIntegerField(
        validators=[MinValueValidator(1)]
    )

    reference = models.CharField(max_length=150, blank=True)
    reference_key = models.CharField(
        max_length=150,
        unique=True,
        null=True,
        blank=True
    )

    notes = models.TextField(blank=True)

    created_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        related_name="stock_movements"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return (
            f"{self.get_movement_type_display()} - "
            f"{self.medicine.name} - {self.quantity}"
        )

    def clean(self):
        if self.batch_id and self.medicine_id:
            if self.batch.medicine_id != self.medicine_id:
                raise ValidationError(
                    "The selected batch does not belong to this medicine."
                )
