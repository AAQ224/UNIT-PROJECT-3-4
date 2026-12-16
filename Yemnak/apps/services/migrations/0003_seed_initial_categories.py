from django.db import migrations


def seed(apps, schema_editor):
    from apps.services.management.commands.seed_categories import CATEGORIES

    Category = apps.get_model("services", "Category")
    for order, data in enumerate(CATEGORIES, start=1):
        Category.objects.get_or_create(
            slug=data["slug"],
            defaults={
                "name": data["name"],
                "icon": data["icon"],
                "description": data["description"],
                "fields_schema": data["fields_schema"],
                "order": order,
            },
        )


class Migration(migrations.Migration):

    dependencies = [
        ("services", "0002_service_serviceavailability_serviceimage_and_more"),
    ]

    operations = [
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
