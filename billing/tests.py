from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from medicines.models import Category, Medicine, MedicineUnit, MedicineBatch, StockMovement
from .models import Sale, Payment, SaleBatchAllocation
from .services import create_sale


class BillingCheckoutTests(TestCase):

    def setUp(self):
        self.staff = User.objects.create_user(
            username="billing_staff",
            password="TestPassword123!",
            role=User.Roles.STAFF,
        )

        self.category = Category.objects.create(name="Test Medicines")

        self.medicine = Medicine.objects.create(
            name="Test Paracetamol",
            generic_name="Paracetamol",
            strength="500 mg",
            dosage_form="Tablet",
            category=self.category,
        )

        self.tablet = MedicineUnit.objects.create(
            medicine=self.medicine,
            name="Tablet",
            conversion_factor=1,
            selling_price=Decimal("10.00"),
        )

        self.strip = MedicineUnit.objects.create(
            medicine=self.medicine,
            name="Strip",
            conversion_factor=10,
            selling_price=Decimal("100.00"),
        )

        self.today = timezone.localdate()

    def create_batch(self, number, quantity, cost, expiry):
        return MedicineBatch.objects.create(
            medicine=self.medicine,
            batch_number=number,
            expiry_date=expiry,
            quantity_in_base_units=quantity,
            purchase_cost_per_base_unit=Decimal(cost),
        )

    def sell(self, quantity, unit=None, payments=None):
        return create_sale(
            user=self.staff,
            items=[{
                "medicine_id": self.medicine.pk,
                "unit_id": (unit or self.tablet).pk,
                "quantity": quantity,
            }],
            payments=payments or [],
        )

    def test_fefo_allocation_and_batch_costing(self):
        later_batch = self.create_batch(
            "LATER", 10, "4.000000", self.today + timedelta(days=120)
        )
        earlier_batch = self.create_batch(
            "EARLIER", 5, "5.000000", self.today + timedelta(days=60)
        )

        sale = self.sell(8)

        earlier_batch.refresh_from_db()
        later_batch.refresh_from_db()

        self.assertEqual(earlier_batch.quantity_in_base_units, 0)
        self.assertEqual(later_batch.quantity_in_base_units, 7)

        allocations = list(
            sale.items.get().batch_allocations.order_by("id")
        )

        self.assertEqual(len(allocations), 2)
        self.assertEqual(allocations[0].batch_id, earlier_batch.pk)
        self.assertEqual(allocations[0].quantity_in_base_units, 5)
        self.assertEqual(allocations[0].total_cost, Decimal("25.00"))
        self.assertEqual(allocations[1].batch_id, later_batch.pk)
        self.assertEqual(allocations[1].quantity_in_base_units, 3)
        self.assertEqual(allocations[1].total_cost, Decimal("12.00"))

        self.assertEqual(sale.total_cost, Decimal("37.00"))
        self.assertEqual(sale.gross_profit, Decimal("43.00"))

        self.assertEqual(
            StockMovement.objects.filter(
                movement_type=StockMovement.MovementType.SALE
            ).count(),
            2,
        )

    def test_batch_is_sellable_on_its_expiry_date(self):
        batch = self.create_batch(
            "EXPIRES-TODAY", 10, "4.000000", self.today
        )

        sale = self.sell(2)

        batch.refresh_from_db()

        self.assertEqual(batch.quantity_in_base_units, 8)
        self.assertEqual(sale.items.get().batch_allocations.get().batch_id, batch.pk)

    def test_search_includes_stock_expiring_today(self):
        self.create_batch(
            "SEARCH-TODAY", 10, "4.000000", self.today
        )

        self.client.force_login(self.staff)
        response = self.client.get(
            "/billing/medicine-search/",
            {"q": "Paracetamol"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["results"][0]["available_stock"],
            10,
        )


    def test_expired_batch_is_never_sold(self):
        expired = self.create_batch(
            "EXPIRED", 20, "2.000000", self.today - timedelta(days=1)
        )
        valid = self.create_batch(
            "VALID", 10, "4.000000", self.today + timedelta(days=90)
        )

        sale = self.sell(5)

        expired.refresh_from_db()
        valid.refresh_from_db()

        self.assertEqual(expired.quantity_in_base_units, 20)
        self.assertEqual(valid.quantity_in_base_units, 5)
        self.assertEqual(
            sale.items.get().batch_allocations.get().batch_id,
            valid.pk,
        )

    def test_insufficient_stock_rolls_back_entire_sale(self):
        batch = self.create_batch(
            "LIMITED", 5, "3.000000", self.today + timedelta(days=90)
        )

        with self.assertRaises(ValidationError):
            self.sell(6)

        batch.refresh_from_db()

        self.assertEqual(batch.quantity_in_base_units, 5)
        self.assertEqual(Sale.objects.count(), 0)
        self.assertEqual(SaleBatchAllocation.objects.count(), 0)
        self.assertEqual(
            StockMovement.objects.filter(
                movement_type=StockMovement.MovementType.SALE
            ).count(),
            0,
        )

    def test_partial_payment_records_correct_balance(self):
        self.create_batch(
            "PAYMENT", 20, "4.000000", self.today + timedelta(days=90)
        )

        sale = self.sell(
            5,
            payments=[{
                "method": Payment.Method.CASH,
                "amount": "20.00",
            }],
        )

        self.assertEqual(sale.total_amount, Decimal("50.00"))
        self.assertEqual(sale.amount_paid, Decimal("20.00"))
        self.assertEqual(sale.balance_due, Decimal("30.00"))

    def test_overpayment_is_rejected_without_creating_sale(self):
        self.create_batch(
            "OVERPAY", 20, "4.000000", self.today + timedelta(days=90)
        )

        with self.assertRaises(ValidationError):
            self.sell(
                5,
                payments=[{
                    "method": Payment.Method.CASH,
                    "amount": "60.00",
                }],
            )

        self.assertEqual(Sale.objects.count(), 0)

    def test_staff_can_generate_bill_using_configured_price(self):
        self.create_batch(
            "STAFF", 20, "4.000000", self.today + timedelta(days=90)
        )

        self.tablet.selling_price = Decimal("12.00")
        self.tablet.save(update_fields=["selling_price"])

        sale = self.sell(2)

        item = sale.items.get()

        self.assertEqual(item.unit_price, Decimal("12.00"))
        self.assertEqual(item.line_total, Decimal("24.00"))
        self.assertEqual(sale.created_by, self.staff)

    def test_medicine_search_returns_active_medicine_and_stock(self):
        self.create_batch(
            "SEARCH", 25, "4.000000", self.today + timedelta(days=90)
        )

        self.client.force_login(self.staff)
        response = self.client.get(
            "/billing/medicine-search/",
            {"q": "Paracetamol"},
        )

        self.assertEqual(response.status_code, 200)

        result = response.json()["results"][0]

        self.assertEqual(result["name"], "Test Paracetamol")
        self.assertEqual(result["available_stock"], 25)
        self.assertEqual(len(result["units"]), 2)
        self.assertEqual(result["units"][0]["selling_price"], "10.00")

    def test_medicine_search_excludes_inactive_units(self):
        inactive_unit = MedicineUnit.objects.create(
            medicine=self.medicine,
            name="Inactive Pack",
            conversion_factor=5,
            selling_price=Decimal("40.00"),
            is_active=False,
        )

        self.client.force_login(self.staff)
        response = self.client.get(
            "/billing/medicine-search/",
            {"q": "Paracetamol"},
        )

        self.assertEqual(response.status_code, 200)

        result = response.json()["results"][0]
        returned_unit_ids = [unit["id"] for unit in result["units"]]

        self.assertNotIn(inactive_unit.id, returned_unit_ids)


    def test_packaging_quantity_converts_to_base_units(self):
        batch = self.create_batch(
            "STRIP", 100, "4.000000", self.today + timedelta(days=90)
        )

        sale = self.sell(2, unit=self.strip)

        batch.refresh_from_db()
        item = sale.items.get()

        self.assertEqual(item.quantity_in_base_units, 20)
        self.assertEqual(batch.quantity_in_base_units, 80)
        self.assertEqual(sale.total_amount, Decimal("200.00"))


    def test_staff_and_admin_can_open_checkout(self):
        admin = User.objects.create_user(
            username="billing_admin",
            password="TestPassword123!",
            role=User.Roles.ADMIN,
        )

        for user in (self.staff, admin):
            self.client.force_login(user)
            response = self.client.get("/billing/")

            self.assertEqual(response.status_code, 200)

    def test_unauthorized_role_cannot_open_checkout(self):
        unauthorized = User.objects.create_user(
            username="unauthorized",
            password="TestPassword123!",
            role="OTHER",
        )

        self.client.force_login(unauthorized)
        response = self.client.get("/billing/")

        self.assertEqual(response.status_code, 403)

    def test_unauthenticated_user_is_redirected_to_login(self):
        response = self.client.get("/billing/")

        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response.url)

    def test_checkout_rejects_invalid_request_data(self):
        self.client.force_login(self.staff)

        cases = [
            (b"not-json", 400),
            (b"[]", 400),
            (b'{"items": []}', 400),
            (b'{"items": "invalid"}', 400),
            (b'{"items": [1]}', 400),
            (b'{"items": [{"medicine_id": 1, "unit_id": 1, "quantity": 1}], "payments": "invalid"}', 400),
            (b'{"items": [{"medicine_id": 1, "unit_id": 1, "quantity": 1}], "payments": [1]}', 400),
        ]

        for payload, expected_status in cases:
            with self.subTest(payload=payload):
                response = self.client.post(
                    "/billing/create/",
                    data=payload,
                    content_type="application/json",
                )
                self.assertEqual(response.status_code, expected_status)

        self.assertEqual(Sale.objects.count(), 0)

    def test_checkout_uses_database_price_not_submitted_price(self):
        batch = self.create_batch(
            "PRICE-SECURITY", 20, "4.000000",
            self.today + timedelta(days=90),
        )

        self.client.force_login(self.staff)

        response = self.client.post(
            "/billing/create/",
            data={
                "items": [{
                    "medicine_id": self.medicine.pk,
                    "unit_id": self.tablet.pk,
                    "quantity": 2,
                    "unit_price": "0.01",
                }],
                "payments": [],
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 201)

        sale = Sale.objects.get()
        item = sale.items.get()

        self.assertEqual(item.unit_price, Decimal("10.00"))
        self.assertEqual(item.line_total, Decimal("20.00"))
        self.assertEqual(sale.total_amount, Decimal("20.00"))
        self.assertEqual(
            response.json()["invoice_url"],
            f"/billing/invoice/{sale.pk}/",
        )

        batch.refresh_from_db()
        self.assertEqual(batch.quantity_in_base_units, 18)

    def test_staff_cannot_view_another_staff_members_invoice(self):
        self.create_batch(
            "PRIVATE-INVOICE", 20, "4.000000",
            self.today + timedelta(days=90),
        )

        sale = self.sell(2)

        another_staff = User.objects.create_user(
            username="another_staff",
            password="TestPassword123!",
            role=User.Roles.STAFF,
        )

        self.client.force_login(another_staff)
        response = self.client.get(f"/billing/invoice/{sale.pk}/")

        self.assertEqual(response.status_code, 403)

    def test_admin_can_view_staff_invoice(self):
        self.create_batch(
            "ADMIN-INVOICE", 20, "4.000000",
            self.today + timedelta(days=90),
        )

        sale = self.sell(2)

        admin = User.objects.create_user(
            username="invoice_admin",
            password="TestPassword123!",
            role=User.Roles.ADMIN,
        )

        self.client.force_login(admin)
        response = self.client.get(f"/billing/invoice/{sale.pk}/")

        self.assertEqual(response.status_code, 200)

    def test_staff_can_view_own_invoice(self):
        self.create_batch(
            "OWN-INVOICE", 20, "4.000000",
            self.today + timedelta(days=90),
        )

        sale = self.sell(2)

        self.client.force_login(self.staff)
        response = self.client.get(f"/billing/invoice/{sale.pk}/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, sale.invoice_number)


    def test_pharmacy_staff_cannot_access_django_admin(self):
        self.staff.is_staff = True
        self.staff.save(update_fields=["is_staff"])

        self.client.force_login(self.staff)
        response = self.client.get("/admin/")

        self.assertEqual(response.status_code, 403)

    def test_pharmacy_admin_can_access_django_admin(self):
        admin = User.objects.create_user(
            username="django_admin_user",
            password="TestPassword123!",
            role=User.Roles.ADMIN,
            is_staff=True,
        )

        self.client.force_login(admin)
        response = self.client.get("/admin/")

        self.assertEqual(response.status_code, 200)

    def test_unauthenticated_user_can_reach_admin_login(self):
        response = self.client.get("/admin/")

        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response.url)
from billing.services import create_sale


class AdditionalPaymentTests(TestCase):

    def setUp(self):
        self.staff = User.objects.create_user(
            username="payment_staff",
            password="TestPassword123!",
            role=User.Roles.STAFF,
        )
        self.other_staff = User.objects.create_user(
            username="other_payment_staff",
            password="TestPassword123!",
            role=User.Roles.STAFF,
        )
        self.admin = User.objects.create_user(
            username="payment_admin",
            password="TestPassword123!",
            role=User.Roles.ADMIN,
        )
        self.unauthorized = User.objects.create_user(
            username="payment_unauthorized",
            password="TestPassword123!",
            role="OTHER",
        )

        category = Category.objects.create(name="Payment Test Category")
        self.medicine = Medicine.objects.create(
            name="Payment Test Medicine",
            generic_name="Test Medicine",
            strength="500 mg",
            dosage_form="Tablet",
            category=category,
        )
        self.unit = MedicineUnit.objects.create(
            medicine=self.medicine,
            name="Tablet",
            conversion_factor=1,
            selling_price=Decimal("10.00"),
        )
        self.batch = MedicineBatch.objects.create(
            medicine=self.medicine,
            batch_number="PAYMENT-TEST-BATCH",
            expiry_date=timezone.localdate() + timedelta(days=180),
            quantity_in_base_units=20,
            purchase_cost_per_base_unit=Decimal("4.000000"),
        )

    def create_invoice(self, user=None, initial_payment="20.00"):
        user = user or self.staff
        return create_sale(
            user=user,
            items=[{
                "medicine_id": self.medicine.pk,
                "unit_id": self.unit.pk,
                "quantity": 5,
            }],
            payments=[{
                "method": Payment.Method.CASH,
                "amount": initial_payment,
            }] if initial_payment is not None else [],
        )

    def payment_url(self, sale):
        return f"/billing/invoice/{sale.pk}/record-payment/"

    def test_additional_payment_updates_balance_and_history_without_changing_stock(self):
        sale = self.create_invoice()
        self.batch.refresh_from_db()
        original_total = sale.total_amount
        original_stock = self.batch.quantity_in_base_units
        original_movements = StockMovement.objects.count()

        self.client.force_login(self.staff)
        response = self.client.post(
            self.payment_url(sale),
            {
                "method": Payment.Method.BANK,
                "amount": "10.00",
                "reference_number": "BANK-REF-123",
                "notes": "Additional payment",
            },
        )

        self.assertEqual(response.status_code, 302)

        sale.refresh_from_db()
        self.batch.refresh_from_db()

        self.assertEqual(sale.total_amount, original_total)
        self.assertEqual(sale.amount_paid, Decimal("30.00"))
        self.assertEqual(sale.balance_due, Decimal("20.00"))
        self.assertEqual(self.batch.quantity_in_base_units, original_stock)
        self.assertEqual(StockMovement.objects.count(), original_movements)
        self.assertEqual(sale.payments.count(), 2)

        payment = sale.payments.order_by("-id").first()
        self.assertEqual(payment.amount, Decimal("10.00"))
        self.assertEqual(payment.method, Payment.Method.BANK)
        self.assertEqual(payment.reference_number, "BANK-REF-123")
        self.assertEqual(payment.notes, "Additional payment")
        self.assertEqual(payment.received_by, self.staff)

    def test_overpayment_is_rejected(self):
        sale = self.create_invoice()

        self.client.force_login(self.staff)
        response = self.client.post(
            self.payment_url(sale),
            {"method": Payment.Method.CASH, "amount": "31.00"},
        )

        self.assertEqual(response.status_code, 400)
        sale.refresh_from_db()
        self.assertEqual(sale.amount_paid, Decimal("20.00"))
        self.assertEqual(sale.payments.count(), 1)

    def test_zero_payment_is_rejected(self):
        sale = self.create_invoice()

        self.client.force_login(self.staff)
        response = self.client.post(
            self.payment_url(sale),
            {"method": Payment.Method.CASH, "amount": "0"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(sale.payments.count(), 1)

    def test_staff_cannot_record_payment_for_another_staff_invoice(self):
        sale = self.create_invoice(user=self.other_staff)

        self.client.force_login(self.staff)
        response = self.client.post(
            self.payment_url(sale),
            {"method": Payment.Method.CASH, "amount": "10.00"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(sale.payments.count(), 1)

    def test_admin_can_record_payment_for_another_staff_invoice(self):
        sale = self.create_invoice(user=self.other_staff)

        self.client.force_login(self.admin)
        response = self.client.post(
            self.payment_url(sale),
            {"method": Payment.Method.CASH, "amount": "10.00"},
        )

        self.assertEqual(response.status_code, 302)
        sale.refresh_from_db()
        self.assertEqual(sale.amount_paid, Decimal("30.00"))
        self.assertEqual(
            sale.payments.order_by("-id").first().received_by,
            self.admin,
        )

    def test_fully_paid_invoice_rejects_additional_payment(self):
        sale = self.create_invoice(initial_payment="50.00")

        self.client.force_login(self.staff)
        response = self.client.post(
            self.payment_url(sale),
            {"method": Payment.Method.CASH, "amount": "1.00"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(sale.payments.count(), 1)

    def test_unauthorized_user_cannot_record_payment(self):
        sale = self.create_invoice()

        self.client.force_login(self.unauthorized)
        response = self.client.post(
            self.payment_url(sale),
            {"method": Payment.Method.CASH, "amount": "10.00"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(sale.payments.count(), 1)

    def test_payment_endpoint_rejects_get_request(self):
        sale = self.create_invoice()

        self.client.force_login(self.staff)
        response = self.client.get(self.payment_url(sale))

        self.assertEqual(response.status_code, 405)
        self.assertEqual(sale.payments.count(), 1)
