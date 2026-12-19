from django.contrib import admin
from .models import Category, Medicine, MedicineUnit, MedicineBatch


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active")
    search_fields = ("name",)
    list_filter = ("is_active",)


class MedicineUnitInline(admin.TabularInline):
    model = MedicineUnit
    extra = 1
    fields = (
        "name",
        "conversion_factor",
        "selling_price",
        "is_active",
    )


class MedicineBatchInline(admin.TabularInline):
    model = MedicineBatch
    extra = 0
    fields = (
        "batch_number",
        "manufacturing_date",
        "expiry_date",
        "purchase_cost_per_base_unit",
    )


@admin.register(Medicine)
class MedicineAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "strength",
        "category",
        "manufacturer",
        "is_active",
    )
    search_fields = ("name", "generic_name", "barcode")
    list_filter = ("category", "dosage_form", "is_active")
    inlines = [MedicineUnitInline, MedicineBatchInline]


@admin.register(MedicineUnit)
class MedicineUnitAdmin(admin.ModelAdmin):
    list_display = (
        "medicine",
        "name",
        "conversion_factor",
        "selling_price",
        "is_active",
    )
    search_fields = ("medicine__name", "name")
    list_filter = ("is_active",)


@admin.register(MedicineBatch)
class MedicineBatchAdmin(admin.ModelAdmin):
    list_display = (
        "medicine",
        "batch_number",
        "expiry_date",
        "quantity_in_base_units",
        "purchase_cost_per_base_unit",
    )
    search_fields = ("medicine__name", "batch_number")
    list_filter = ("expiry_date",)
    date_hierarchy = "expiry_date"
