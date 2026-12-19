from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):

    class Roles(models.TextChoices):
        ADMIN = "ADMIN", "Admin"
        STAFF = "STAFF", "Staff"

    role = models.CharField(
        max_length=10,
        choices=Roles.choices,
        default=Roles.STAFF,
    )

    @property
    def is_pharmacy_admin(self):
        return self.is_superuser or self.role == self.Roles.ADMIN

    @property
    def is_pharmacy_staff(self):
        return self.role == self.Roles.STAFF

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"
