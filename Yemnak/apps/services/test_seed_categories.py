from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from apps.providers.models import ProviderProfile

from .models import Category, Service
from .validators import validate_fields_schema


def run_seed():
    out = StringIO()
    call_command("seed_categories", stdout=out)
    return out.getvalue()


class SeedCategoriesTests(TestCase):
    def test_creates_nine_active_categories(self):
        run_seed()
        self.assertEqual(Category.objects.count(), 9)
        self.assertEqual(Category.objects.filter(is_active=True).count(), 9)

    def test_is_idempotent(self):
        run_seed()
        run_seed()
        self.assertEqual(Category.objects.count(), 9)

    def test_restores_deleted_category(self):
        run_seed()
        Category.objects.get(slug="photography").delete()
        run_seed()
        self.assertEqual(Category.objects.count(), 9)

    def test_does_not_overwrite_admin_changes(self):
        run_seed()
        category = Category.objects.get(slug="photography")
        category.name = "اسم معدّل"
        category.is_active = False
        category.save()
        run_seed()
        category.refresh_from_db()
        self.assertEqual(category.name, "اسم معدّل")
        self.assertFalse(category.is_active)

    def test_all_schemas_are_valid(self):
        run_seed()
        for category in Category.objects.all():
            with self.subTest(slug=category.slug):
                category.full_clean()
                validate_fields_schema(category.fields_schema)

    def test_creates_no_providers_or_services(self):
        run_seed()
        self.assertEqual(ProviderProfile.objects.count(), 0)
        self.assertEqual(Service.objects.count(), 0)


class SeedMigrationTests(TestCase):
    def test_categories_exist_after_migrate(self):
        self.assertEqual(Category.objects.count(), 9)
