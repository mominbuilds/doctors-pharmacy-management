from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse


User = get_user_model()


class StaffManagementTests(TestCase):

    def setUp(self):
        self.admin = User.objects.create_user(
            username="testadmin",
            password="Admin!Secure2026",
            role=User.Roles.ADMIN,
        )
        self.staff = User.objects.create_user(
            username="teststaff",
            password="Staff!Secure2026",
            role=User.Roles.STAFF,
        )
        self.client.force_login(self.admin)

    def test_admin_can_create_staff(self):
        response = self.client.post(
            reverse("accounts:staff_create"),
            {
                "username": "newstaff",
                "first_name": "Test",
                "last_name": "Employee",
                "email": "staff@example.com",
                "password1": "Secure!Pharmacy2026",
                "password2": "Secure!Pharmacy2026",
            },
        )

        self.assertRedirects(response, reverse("accounts:staff_list"))

        new_staff = User.objects.get(username="newstaff")
        self.assertEqual(new_staff.role, User.Roles.STAFF)
        self.assertTrue(new_staff.check_password("Secure!Pharmacy2026"))
        self.assertFalse(new_staff.is_superuser)
        self.assertFalse(new_staff.is_staff)

    def test_staff_credentials_reject_wrong_admin_password(self):
        response = self.client.post(
            reverse("accounts:staff_credentials", args=[self.staff.pk]),
            {
                "new_username": "updatedstaff",
                "admin_password": "WrongPassword",
            },
        )

        self.staff.refresh_from_db()
        self.assertEqual(self.staff.username, "teststaff")
        self.assertContains(response, "Admin password is incorrect.")

    def test_admin_can_change_staff_username_with_password(self):
        response = self.client.post(
            reverse("accounts:staff_credentials", args=[self.staff.pk]),
            {
                "new_username": "updatedstaff",
                "admin_password": "Admin!Secure2026",
            },
        )

        self.assertRedirects(response, reverse("accounts:staff_list"))
        self.staff.refresh_from_db()
        self.assertEqual(self.staff.username, "updatedstaff")

    def test_admin_can_change_own_username_and_password(self):
        response = self.client.post(
            reverse("accounts:admin_credentials"),
            {
                "new_username": "updatedadmin",
                "new_password1": "New!AdminPassword2026",
                "new_password2": "New!AdminPassword2026",
                "admin_password": "Admin!Secure2026",
            },
        )

        self.assertRedirects(response, reverse("accounts:dashboard"))

        self.admin.refresh_from_db()
        self.assertEqual(self.admin.username, "updatedadmin")
        self.assertTrue(
            self.admin.check_password("New!AdminPassword2026")
        )

        dashboard_response = self.client.get(
            reverse("accounts:dashboard")
        )
        self.assertEqual(dashboard_response.status_code, 200)

    def test_staff_cannot_access_staff_management(self):
        self.client.force_login(self.staff)

        response = self.client.get(reverse("accounts:staff_list"))

        self.assertEqual(response.status_code, 403)
