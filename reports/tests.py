from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from billing.models import Sale, SaleItem, SaleBatchAllocation, Payment
from medicines.models import Category, Medicine, MedicineUnit, MedicineBatch
from purchases.models import Supplier, Purchase, PurchaseItem


class FinancialReportsTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="reports_admin_test",
            password="test-password-123",
            role=User.Roles.ADMIN,
        )
        self.staff = User.objects.create_user(
            username="reports_staff_test",
            password="test-password-123",
            role=User.Roles.STAFF,
        )
        self.url = reverse("reports:financial_reports")

    def test_admin_can_open_financial_reports(self):
        self.client.force_login(self.admin)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "reports/financial_reports.html")
        self.assertEqual(response.context["sales_count"], 0)
        self.assertEqual(response.context["net_sales"], 0)

    def test_staff_cannot_open_financial_reports(self):
        self.client.force_login(self.staff)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

    def test_financial_report_calculations(self):
        now = timezone.now()

        category = Category.objects.create(name="Report Test Category")
        medicine = Medicine.objects.create(
            name="Report Test Medicine",
            category=category,
        )
        unit = MedicineUnit.objects.create(
            medicine=medicine,
            name="Tablet",
            conversion_factor=1,
            selling_price=Decimal("100.00"),
        )
        batch = MedicineBatch.objects.create(
            medicine=medicine,
            batch_number="REPORT-BATCH-01",
            expiry_date=timezone.localdate() + timezone.timedelta(days=365),
            quantity_in_base_units=100,
            purchase_cost_per_base_unit=Decimal("30.000000"),
        )

        sale = Sale.objects.create(
            invoice_number="REPORT-INV-001",
            subtotal=Decimal("120.00"),
            discount=Decimal("20.00"),
            total_amount=Decimal("100.00"),
            status=Sale.Status.COMPLETED,
            sold_at=now,
            created_by=self.admin,
        )

        sale_item = SaleItem.objects.create(
            sale=sale,
            medicine=medicine,
            medicine_unit=unit,
            medicine_name=medicine.name,
            unit_name="Tablet",
            quantity=1,
            conversion_factor=1,
            quantity_in_base_units=1,
            unit_price=Decimal("120.00"),
            line_total=Decimal("120.00"),
        )

        SaleBatchAllocation.objects.create(
            sale_item=sale_item,
            batch=batch,
            quantity_in_base_units=1,
            purchase_cost_per_base_unit=Decimal("30.000000"),
            total_cost=Decimal("30.00"),
        )

        Payment.objects.create(
            sale=sale,
            method=Payment.Method.CASH,
            amount=Decimal("60.00"),
            received_at=now,
            received_by=self.admin,
        )

        # This cancelled sale must not affect the report.
        Sale.objects.create(
            invoice_number="REPORT-INV-CANCELLED",
            subtotal=Decimal("500.00"),
            discount=Decimal("0.00"),
            total_amount=Decimal("500.00"),
            status=Sale.Status.CANCELLED,
            sold_at=now,
            created_by=self.admin,
        )

        supplier = Supplier.objects.create(name="Report Test Supplier")

        posted_purchase = Purchase.objects.create(
            supplier=supplier,
            status=Purchase.Status.POSTED,
            posted_at=now,
            created_by=self.admin,
        )
        PurchaseItem.objects.create(
            purchase=posted_purchase,
            medicine=medicine,
            medicine_unit=unit,
            quantity=2,
            purchase_unit_cost=Decimal("100.00"),
            batch_number="PURCHASE-POSTED-01",
            expiry_date=timezone.localdate() + timezone.timedelta(days=365),
        )

        # Draft and cancelled purchases must not be counted.
        draft_purchase = Purchase.objects.create(
            supplier=supplier,
            status=Purchase.Status.DRAFT,
            created_by=self.admin,
        )
        PurchaseItem.objects.create(
            purchase=draft_purchase,
            medicine=medicine,
            medicine_unit=unit,
            quantity=3,
            purchase_unit_cost=Decimal("100.00"),
            batch_number="PURCHASE-DRAFT-01",
            expiry_date=timezone.localdate() + timezone.timedelta(days=365),
        )

        cancelled_purchase = Purchase.objects.create(
            supplier=supplier,
            status=Purchase.Status.CANCELLED,
            posted_at=now,
            created_by=self.admin,
        )
        PurchaseItem.objects.create(
            purchase=cancelled_purchase,
            medicine=medicine,
            medicine_unit=unit,
            quantity=4,
            purchase_unit_cost=Decimal("100.00"),
            batch_number="PURCHASE-CANCELLED-01",
            expiry_date=timezone.localdate() + timezone.timedelta(days=365),
        )

        self.client.force_login(self.admin)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        expected_values = {
            "subtotal": Decimal("120.00"),
            "discounts": Decimal("20.00"),
            "net_sales": Decimal("100.00"),
            "cogs": Decimal("30.00"),
            "gross_profit": Decimal("70.00"),
            "payments_total": Decimal("60.00"),
            "outstanding": Decimal("40.00"),
            "purchase_expenditure": Decimal("200.00"),
            "sales_count": 1,
            "payment_count": 1,
            "purchase_count": 1,
            "unpaid_invoice_count": 1,
        }

        for field, expected in expected_values.items():
            with self.subTest(field=field):
                self.assertEqual(response.context[field], expected)
