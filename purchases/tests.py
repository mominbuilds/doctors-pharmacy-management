from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from medicines.models import (
    Category,
    Medicine,
    MedicineUnit,
    MedicineBatch,
    StockMovement,
)
from .models import Supplier, Purchase, PurchaseItem
from .services import post_purchase


class PurchaseStockReceivingTests(TestCase):

    def setUp(self):
        self.admin = User.objects.create_user(
            username="purchase_admin",
            password="TestPassword123!",
            role=User.Roles.ADMIN,
        )

        self.staff = User.objects.create_user(
            username="purchase_staff",
            password="TestPassword123!",
            role=User.Roles.STAFF,
        )

        self.category = Category.objects.create(
            name="Purchase Test Category"
        )

        self.medicine = Medicine.objects.create(
            name="Purchase Test Paracetamol",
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

        self.box = MedicineUnit.objects.create(
            medicine=self.medicine,
            name="Box",
            conversion_factor=100,
            selling_price=Decimal("900.00"),
        )

        self.supplier = Supplier.objects.create(
            name="Purchase Test Supplier"
        )

        self.today = timezone.localdate()
        self.valid_expiry = self.today + timedelta(days=180)

    def create_purchase(self):
        return Purchase.objects.create(
            supplier=self.supplier,
            invoice_number="SUP-TEST-001",
            purchase_date=self.today,
            created_by=self.admin,
        )

    def add_item(
        self,
        purchase,
        *,
        unit,
        quantity,
        cost,
        batch_number,
        expiry=None,
    ):
        return PurchaseItem.objects.create(
            purchase=purchase,
            medicine=self.medicine,
            medicine_unit=unit,
            quantity=quantity,
            purchase_unit_cost=Decimal(cost),
            batch_number=batch_number,
            expiry_date=expiry or self.valid_expiry,
        )

    def test_multiple_items_receive_correct_stock_and_costs(self):
        purchase = self.create_purchase()

        strip_item = self.add_item(
            purchase,
            unit=self.strip,
            quantity=5,
            cost="50.00",
            batch_number="STRIP-001",
        )

        box_item = self.add_item(
            purchase,
            unit=self.box,
            quantity=2,
            cost="400.00",
            batch_number="BOX-001",
        )

        self.assertEqual(purchase.total_amount, Decimal("1050.00"))

        post_purchase(purchase.pk, self.admin)

        purchase.refresh_from_db()
        strip_item.refresh_from_db()
        box_item.refresh_from_db()

        self.assertEqual(purchase.status, Purchase.Status.POSTED)

        self.assertIsNotNone(strip_item.inventory_batch_id)
        self.assertIsNotNone(box_item.inventory_batch_id)

        strip_batch = strip_item.inventory_batch
        box_batch = box_item.inventory_batch

        self.assertEqual(strip_batch.quantity_in_base_units, 50)
        self.assertEqual(box_batch.quantity_in_base_units, 200)

        self.assertEqual(
            strip_batch.purchase_cost_per_base_unit,
            Decimal("5.000000"),
        )
        self.assertEqual(
            box_batch.purchase_cost_per_base_unit,
            Decimal("4.000000"),
        )

        self.assertEqual(
            StockMovement.objects.filter(
                movement_type=StockMovement.MovementType.PURCHASE
            ).count(),
            2,
        )

    def test_purchase_creates_stock_movement_for_each_item(self):
        purchase = self.create_purchase()

        first = self.add_item(
            purchase,
            unit=self.tablet,
            quantity=20,
            cost="4.00",
            batch_number="LEDGER-001",
        )

        second = self.add_item(
            purchase,
            unit=self.strip,
            quantity=3,
            cost="35.00",
            batch_number="LEDGER-002",
        )

        post_purchase(purchase.pk, self.admin)

        first.refresh_from_db()
        second.refresh_from_db()

        first_movement = StockMovement.objects.get(
            reference_key=f"purchase-item-{first.pk}"
        )
        second_movement = StockMovement.objects.get(
            reference_key=f"purchase-item-{second.pk}"
        )

        self.assertEqual(first_movement.quantity, 20)
        self.assertEqual(second_movement.quantity, 30)

        self.assertEqual(first_movement.batch_id, first.inventory_batch_id)
        self.assertEqual(second_movement.batch_id, second.inventory_batch_id)

    def test_posting_already_posted_purchase_does_not_add_stock_again(self):
        purchase = self.create_purchase()

        item = self.add_item(
            purchase,
            unit=self.strip,
            quantity=4,
            cost="40.00",
            batch_number="DUPLICATE-001",
        )

        post_purchase(purchase.pk, self.admin)

        item.refresh_from_db()
        batch_id = item.inventory_batch_id

        with self.assertRaises(ValidationError):
            post_purchase(purchase.pk, self.admin)

        self.assertEqual(
            MedicineBatch.objects.filter(
                pk=batch_id
            ).get().quantity_in_base_units,
            40,
        )

        self.assertEqual(
            StockMovement.objects.filter(
                reference_key=f"purchase-item-{item.pk}"
            ).count(),
            1,
        )

        self.assertEqual(MedicineBatch.objects.count(), 1)

    def test_staff_cannot_post_purchase(self):
        purchase = self.create_purchase()

        self.add_item(
            purchase,
            unit=self.tablet,
            quantity=10,
            cost="5.00",
            batch_number="STAFF-001",
        )

        with self.assertRaises(ValidationError):
            post_purchase(purchase.pk, self.staff)

        purchase.refresh_from_db()

        self.assertEqual(purchase.status, Purchase.Status.DRAFT)
        self.assertEqual(MedicineBatch.objects.count(), 0)
        self.assertEqual(StockMovement.objects.count(), 0)

    def test_expired_item_rolls_back_entire_purchase(self):
        purchase = self.create_purchase()

        self.add_item(
            purchase,
            unit=self.tablet,
            quantity=10,
            cost="5.00",
            batch_number="VALID-FIRST",
        )

        self.add_item(
            purchase,
            unit=self.strip,
            quantity=2,
            cost="40.00",
            batch_number="EXPIRED-SECOND",
            expiry=self.today,
        )

        with self.assertRaises(ValidationError):
            post_purchase(purchase.pk, self.admin)

        purchase.refresh_from_db()

        self.assertEqual(purchase.status, Purchase.Status.DRAFT)
        self.assertEqual(MedicineBatch.objects.count(), 0)
        self.assertEqual(StockMovement.objects.count(), 0)
        self.assertFalse(
            PurchaseItem.objects.filter(
                inventory_batch__isnull=False
            ).exists()
        )

    def test_inactive_supplier_cannot_receive_stock(self):
        purchase = self.create_purchase()

        self.add_item(
            purchase,
            unit=self.tablet,
            quantity=10,
            cost="5.00",
            batch_number="INACTIVE-SUPPLIER",
        )

        self.supplier.is_active = False
        self.supplier.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            post_purchase(purchase.pk, self.admin)

        purchase.refresh_from_db()

        self.assertEqual(purchase.status, Purchase.Status.DRAFT)
        self.assertEqual(MedicineBatch.objects.count(), 0)
        self.assertEqual(StockMovement.objects.count(), 0)
