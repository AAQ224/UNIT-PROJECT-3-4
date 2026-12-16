from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import Category
from .validators import validate_fields_schema


class CategoryModelTests(TestCase):
    def test_defaults_and_str(self):
        category = Category.objects.create(name="القاعات", slug="venues")
        self.assertTrue(category.is_active)
        self.assertEqual(category.fields_schema, [])
        self.assertEqual(str(category), "القاعات")

    def test_slug_is_unique(self):
        Category.objects.create(name="القاعات", slug="venues")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Category.objects.create(name="قاعات أخرى", slug="venues")

    def test_ordering(self):
        Category.objects.create(name="ب", slug="b", order=2)
        Category.objects.create(name="أ", slug="a", order=1)
        slugs = Category.objects.filter(slug__in=["a", "b"]).values_list("slug", flat=True)
        self.assertEqual(list(slugs), ["a", "b"])

    def test_valid_schema(self):
        validate_fields_schema([
            {"name": "max_guests", "label": "الحد الأقصى", "kind": "int", "required": True},
            {"name": "parking", "label": "مواقف", "kind": "bool"},
        ])

    def test_invalid_schemas(self):
        bad = [
            "not a list",
            ["not a dict"],
            [{"name": "Max Guests", "label": "x", "kind": "int"}],
            [{"name": "a", "label": "", "kind": "int"}],
            [{"name": "a", "label": "x", "kind": "file"}],
            [{"name": "a", "label": "x", "kind": "int", "required": "yes"}],
            [
                {"name": "a", "label": "x", "kind": "int"},
                {"name": "a", "label": "y", "kind": "text"},
            ],
        ]
        for schema in bad:
            with self.subTest(schema=schema):
                with self.assertRaises(ValidationError):
                    validate_fields_schema(schema)

    def test_model_full_clean_rejects_bad_schema(self):
        category = Category(name="س", slug="s", fields_schema=[{"name": "a"}])
        with self.assertRaises(ValidationError):
            category.full_clean()
