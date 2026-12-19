from django import forms
from django.core.exceptions import ValidationError
from django.forms import inlineformset_factory

from .models import Category, Medicine, MedicineUnit


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "description", "is_active"]
        widgets = {
            "name": forms.TextInput(attrs={
                "placeholder": "e.g. Tablets",
                "class": "form-control",
            }),
            "description": forms.Textarea(attrs={
                "placeholder": "Brief description (optional)",
                "rows": 3,
                "class": "form-control",
            }),
            "is_active": forms.CheckboxInput(attrs={
                "class": "form-checkbox",
            }),
        }


class MedicineForm(forms.ModelForm):
    class Meta:
        model = Medicine
        fields = [
            "name",
            "generic_name",
            "strength",
            "dosage_form",
            "manufacturer",
            "category",
            "barcode",
            "minimum_stock_level",
            "is_active",
        ]
        widgets = {
            "name": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. Panadol",
            }),
            "generic_name": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. Paracetamol",
            }),
            "strength": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. 500 mg",
            }),
            "dosage_form": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. Tablet, Syrup, Capsule",
            }),
            "manufacturer": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Manufacturer name",
            }),
            "category": forms.Select(attrs={
                "class": "form-control",
            }),
            "barcode": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Optional barcode",
            }),
            "minimum_stock_level": forms.NumberInput(attrs={
                "class": "form-control",
                "min": 0,
                "step": 1,
                "placeholder": "e.g. 100",
            }),
            "is_active": forms.CheckboxInput(attrs={
                "class": "form-checkbox",
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.all()
        self.fields["category"].empty_label = "Select a category"


class MedicineUnitForm(forms.ModelForm):
    class Meta:
        model = MedicineUnit
        fields = [
            "name",
            "conversion_factor",
            "selling_price",
            "is_active",
        ]
        widgets = {
            "name": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. Tablet, Strip, Box",
            }),
            "conversion_factor": forms.NumberInput(attrs={
                "class": "form-control",
                "min": 1,
                "placeholder": "e.g. 10",
            }),
            "selling_price": forms.NumberInput(attrs={
                "class": "form-control",
                "min": 0,
                "step": "0.01",
                "placeholder": "0.00",
            }),
            "is_active": forms.CheckboxInput(attrs={
                "class": "form-checkbox",
            }),
        }


class BaseMedicineUnitFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()

        if any(self.errors):
            return

        base_unit_count = 0
        unit_names = set()

        for form in self.forms:
            data = form.cleaned_data

            if not data or data.get("DELETE"):
                continue

            name = data.get("name", "").strip()

            if not name:
                continue

            normalized_name = name.casefold()

            if normalized_name in unit_names:
                raise ValidationError(
                    "Packaging unit names must be unique for each medicine."
                )

            unit_names.add(normalized_name)

            if data.get("conversion_factor") == 1:
                base_unit_count += 1

        if base_unit_count != 1:
            raise ValidationError(
                "Each medicine must have exactly one base unit "
                "with a conversion factor of 1."
            )


MedicineUnitFormSet = inlineformset_factory(
    Medicine,
    MedicineUnit,
    form=MedicineUnitForm,
    formset=BaseMedicineUnitFormSet,
    extra=1,
    min_num=1,
    validate_min=True,
    can_delete=False,
)


MedicineUnitEditFormSet = inlineformset_factory(
    Medicine,
    MedicineUnit,
    form=MedicineUnitForm,
    formset=BaseMedicineUnitFormSet,
    extra=0,
    min_num=1,
    validate_min=True,
    can_delete=True,
)
