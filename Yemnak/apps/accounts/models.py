from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):

    class Role(models.TextChoices):
        CUSTOMER = "customer", "عميل"
        PROVIDER = "provider", "مزود خدمة"

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.CUSTOMER,
        verbose_name="نوع الحساب",
        db_index=True,
    )

    @property
    def is_platform_admin(self):
        return self.is_active and self.is_superuser

    @property
    def is_customer(self):
        return (
            self.is_active
            and not self.is_staff
            and not self.is_superuser
            and self.role == self.Role.CUSTOMER
        )

    @property
    def is_provider(self):
        return (
            self.is_active
            and not self.is_staff
            and not self.is_superuser
            and self.role == self.Role.PROVIDER
        )

    def __str__(self):
        return self.username