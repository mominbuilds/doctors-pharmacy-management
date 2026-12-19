from django import forms
from django.core.exceptions import ValidationError
from django.forms import inlineformset_factory

from medicines.models import Medicine, MedicineUnit
from .models import Supplier, Purchase, PurchaseItem


class SupplierForm(forms.ModelForm):
    class Meta:
        model = Supplier
        fields = [
            "name", "contact_person", "phone",
            "email", "address", "notes", "is_active",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "contact_person": forms.TextInput(attrs={"class": "form-control"}),
            "phone": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "address": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "notes": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-checkbox"}),
        }


class PurchaseForm(forms.ModelForm):
    class Meta:
        model = Purchase
        fields = ["supplier", "invoice_number", "purchase_date", "notes"]
        widgets = {
            "supplier": forms.Select(attrs={"class": "form-control"}),
            "invoice_number": forms.TextInput(attrs={"class": "form-control"}),
            "purchase_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "notes": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["supplier"].queryset = Supplier.objects.filter(is_active=True)


class PurchaseItemForm(forms.ModelForm):
    class Meta:
        model = PurchaseItem
        fields = [
            "medicine", "medicine_unit", "quantity",
            "purchase_unit_cost", "batch_number",
            "manufacturing_date", "expiry_date",
        ]
        widgets = {
            "medicine": forms.Select(attrs={"class": "form-control"}),
            "medicine_unit": forms.Select(attrs={"class": "form-control"}),
            "quantity": forms.NumberInput(attrs={"class": "form-control", "min": 1}),
            "purchase_unit_cost": forms.NumberInput(attrs={"class": "form-control", "min": 0, "step": "0.01"}),
            "batch_number": forms.TextInput(attrs={"class": "form-control"}),
            "manufacturing_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "expiry_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["medicine"].queryset = Medicine.objects.filter(is_active=True)
        self.fields["medicine_unit"].queryset = MedicineUnit.objects.filter(
            is_active=True
        ).select_related("medicine")

    def clean(self):
        cleaned = super().clean()
        medicine = cleaned.get("medicine")
        unit = cleaned.get("medicine_unit")
        manufacturing = cleaned.get("manufacturing_date")
        expiry = cleaned.get("expiry_date")

        if medicine and unit and unit.medicine_id != medicine.pk:
            self.add_error(
                "medicine_unit",
                "This packaging unit does not belong to the selected medicine."
            )

        if manufacturing and expiry and manufacturing >= expiry:
            self.add_error(
                "expiry_date",
                "Expiry date must be after the manufacturing date."
            )

        if expiry:
            from django.utils import timezone
            if expiry <= timezone.localdate():
                self.add_error(
                    "expiry_date",
                    "Expired or currently expiring stock cannot be received."
                )

        return cleaned


class BasePurchaseItemFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return

        valid_items = [
            form.cleaned_data
            for form in self.forms
            if form.cleaned_data
            and not form.cleaned_data.get("DELETE")
            and form.cleaned_data.get("medicine")
        ]

        if not valid_items:
            raise ValidationError("Add at least one medicine to this purchase.")


PurchaseItemFormSet = inlineformset_factory(
    Purchase,
    PurchaseItem,
    form=PurchaseItemForm,
    formset=BasePurchaseItemFormSet,
    extra=1,
    can_delete=True,
)
