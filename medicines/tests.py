from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from .models import Category, Medicine, MedicineBatch


class InventoryOverviewTests(TestCase):

    def setUp(self):
        self.today = timezone.localdate()

        self.admin = User.objects.create_user(
            username="inventory_admin",
            password="TestPass123!",
            role=User.Roles.ADMIN,
        )

        self.staff = User.objects.create_user(
            username="inventory_staff",
            password="TestPass123!",
            role=User.Roles.STAFF,
        )

        self.category = Category.objects.create(
            name="Inventory Test Category"
        )

        self.url = reverse("medicines:inventory_overview")

    def create_medicine(self, name, minimum_stock=0, is_active=True):
        return Medicine.objects.create(
            name=name,
            category=self.category,
            minimum_stock_level=minimum_stock,
            is_active=is_active,
        )

    def create_batch(self, medicine, batch_number, expiry_date, quantity):
        return MedicineBatch.objects.create(
            medicine=medicine,
            batch_number=batch_number,
            expiry_date=expiry_date,
            quantity_in_base_units=quantity,
            purchase_cost_per_base_unit="10.000000",
        )

    def test_inventory_summary_and_low_stock_calculation(self):
        medicine = self.create_medicine("Test Panadol")

        self.create_batch(
            medicine,
            "CURRENT-001",
            self.today,
            4,
        )

        self.create_batch(
            medicine,
            "EXPIRED-001",
            self.today - timedelta(days=1),
            7,
        )

        five_left = self.create_medicine("Five Left Medicine")
        self.create_batch(
            five_left,
            "FIVE-001",
            self.today + timedelta(days=30),
            5,
        )

        six_left = self.create_medicine("Six Left Medicine")
        self.create_batch(
            six_left,
            "SIX-001",
            self.today + timedelta(days=30),
            6,
        )

        expired_medicine = self.create_medicine("Expired Medicine")
        self.create_batch(
            expired_medicine,
            "EXPIRED-002",
            self.today - timedelta(days=2),
            20,
        )

        inactive_medicine = self.create_medicine(
            "Inactive Medicine",
            is_active=False,
        )
        self.create_batch(
            inactive_medicine,
            "INACTIVE-001",
            self.today + timedelta(days=10),
            50,
        )

        self.client.force_login(self.admin)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["active_medicine_count"], 4)
        self.assertEqual(response.context["medicines_in_stock"], 3)
        self.assertEqual(response.context["low_stock_count"], 2)

        low_stock = {
            item["medicine"].name: item
            for item in response.context["low_stock_medicines"]
        }

        self.assertEqual(set(low_stock), {
            "Test Panadol",
            "Five Left Medicine",
        })
        self.assertEqual(low_stock["Test Panadol"]["stock"], 4)
        self.assertEqual(low_stock["Test Panadol"]["minimum"], 5)
        self.assertEqual(low_stock["Test Panadol"]["shortage"], 1)
        self.assertEqual(low_stock["Five Left Medicine"]["stock"], 5)
        self.assertEqual(low_stock["Five Left Medicine"]["shortage"], 0)

    def test_expiry_counts_exclude_zero_stock_batches(self):
        medicine = self.create_medicine("Expiry Test Medicine")

        self.create_batch(
            medicine,
            "EXPIRED",
            self.today - timedelta(days=1),
            5,
        )

        self.create_batch(
            medicine,
            "EXPIRING-TODAY",
            self.today,
            3,
        )

        self.create_batch(
            medicine,
            "EXPIRING-30",
            self.today + timedelta(days=30),
            4,
        )

        self.create_batch(
            medicine,
            "AVAILABLE",
            self.today + timedelta(days=31),
            8,
        )

        self.create_batch(
            medicine,
            "EMPTY-EXPIRED",
            self.today - timedelta(days=5),
            0,
        )

        self.client.force_login(self.admin)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["expired_count"], 1)
        self.assertEqual(response.context["near_expiry_count"], 2)
        self.assertEqual(response.context["sellable_batch_count"], 3)

    def test_expiry_filters_return_correct_batches(self):
        medicine = self.create_medicine("Filter Test Medicine")

        expired = self.create_batch(
            medicine,
            "FILTER-EXPIRED",
            self.today - timedelta(days=1),
            5,
        )

        near = self.create_batch(
            medicine,
            "FILTER-NEAR",
            self.today + timedelta(days=10),
            5,
        )

        available = self.create_batch(
            medicine,
            "FILTER-AVAILABLE",
            self.today + timedelta(days=40),
            5,
        )

        self.client.force_login(self.admin)

        cases = [
            ("expired", expired.pk),
            ("near", near.pk),
            ("available", available.pk),
        ]

        for status, expected_id in cases:
            with self.subTest(status=status):
                response = self.client.get(
                    self.url,
                    {"status": status},
                )

                self.assertEqual(response.status_code, 200)
                returned_ids = [
                    batch.pk
                    for batch in response.context["batches"]
                ]

                self.assertEqual(returned_ids, [expected_id])

    def test_batch_search_matches_medicine_and_batch_number(self):
        medicine = self.create_medicine("Searchable Panadol")

        matching_batch = self.create_batch(
            medicine,
            "SPECIAL-BATCH-123",
            self.today + timedelta(days=60),
            10,
        )

        self.client.force_login(self.admin)

        response = self.client.get(
            self.url,
            {"q": "SPECIAL-BATCH-123"},
        )

        self.assertEqual(response.status_code, 200)

        returned_ids = [
            batch.pk
            for batch in response.context["batches"]
        ]

        self.assertEqual(returned_ids, [matching_batch.pk])

        response = self.client.get(
            self.url,
            {"q": "Searchable Panadol"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            len(response.context["batches"]),
            1,
        )

    def test_admin_can_access_inventory_overview(self):
        self.client.force_login(self.admin)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

    def test_staff_receives_forbidden_response(self):
        self.client.force_login(self.staff)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response.url)
