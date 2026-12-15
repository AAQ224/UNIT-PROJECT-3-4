from django.core.management.base import BaseCommand
from django.db import transaction

from apps.services.models import Category
from apps.services.validators import validate_fields_schema

CATEGORIES = [
    {
        "slug": "wedding-halls",
        "name": "قاعات الأفراح",
        "icon": "bi-building",
        "description": "قاعات ومراكز للأفراح والمناسبات الكبيرة.",
        "fields_schema": [
            {"name": "max_guests", "label": "الحد الأقصى للضيوف", "kind": "int", "required": True},
            {"name": "separate_sections", "label": "قسم منفصل للرجال والنساء", "kind": "bool"},
            {"name": "parking", "label": "مواقف سيارات متوفرة", "kind": "bool"},
            {"name": "facilities", "label": "المرافق", "kind": "text"},
        ],
    },
    {
        "slug": "chalets",
        "name": "الاستراحات والشاليهات",
        "icon": "bi-house-door",
        "description": "استراحات وشاليهات للمناسبات الخاصة والتجمعات.",
        "fields_schema": [
            {"name": "max_guests", "label": "الحد الأقصى للضيوف", "kind": "int", "required": True},
            {"name": "bedrooms", "label": "عدد الغرف", "kind": "int"},
            {"name": "pool", "label": "مسبح", "kind": "bool"},
            {"name": "facilities", "label": "المرافق", "kind": "text"},
        ],
    },
    {
        "slug": "hospitality",
        "name": "الضيافة والصبابين",
        "icon": "bi-cup-hot",
        "description": "فرق الضيافة والقهوة والشاي والصبابين.",
        "fields_schema": [
            {"name": "staff_count", "label": "عدد العاملين", "kind": "int", "required": True},
            {"name": "max_guests", "label": "الحد الأقصى للضيوف", "kind": "int"},
            {"name": "duration_hours", "label": "مدة الخدمة (ساعات)", "kind": "decimal"},
            {"name": "beverages", "label": "المشروبات المشمولة", "kind": "text"},
        ],
    },
    {
        "slug": "photography",
        "name": "التصوير",
        "icon": "bi-camera",
        "description": "تصوير فوتوغرافي وفيديو للمناسبات.",
        "fields_schema": [
            {"name": "duration_hours", "label": "مدة التصوير (ساعات)", "kind": "decimal", "required": True},
            {"name": "photographers_count", "label": "عدد المصورين", "kind": "int", "required": True},
            {"name": "deliverables", "label": "المخرجات", "kind": "text", "required": True},
        ],
    },
    {
        "slug": "catering",
        "name": "التموين والولائم",
        "icon": "bi-basket",
        "description": "بوفيهات وولائم ووجبات للمناسبات.",
        "fields_schema": [
            {"name": "min_guests", "label": "الحد الأدنى للضيوف", "kind": "int", "required": True},
            {"name": "menu", "label": "تفاصيل القائمة", "kind": "text", "required": True},
        ],
    },
]

CATEGORIES += [
    {
        "slug": "folk-entertainment",
        "name": "الفرق الشعبية والترفيه",
        "icon": "bi-music-note-beamed",
        "description": "فرق شعبية وفقرات ترفيهية للمناسبات.",
        "fields_schema": [
            {"name": "duration_hours", "label": "مدة الفقرة (ساعات)", "kind": "decimal", "required": True},
            {"name": "performers_count", "label": "عدد المشاركين", "kind": "int"},
            {"name": "requirements", "label": "متطلبات التجهيز", "kind": "text"},
        ],
    },
    {
        "slug": "decor",
        "name": "الكوش والديكور",
        "icon": "bi-stars",
        "description": "كوش وتنسيق وديكور للمناسبات.",
        "fields_schema": [
            {"name": "items_included", "label": "العناصر المشمولة", "kind": "text", "required": True},
            {"name": "setup_hours", "label": "مدة التركيب (ساعات)", "kind": "decimal"},
        ],
    },
    {
        "slug": "flowers-gifts",
        "name": "الورود والهدايا",
        "icon": "bi-gift",
        "description": "باقات ورد وهدايا وتوزيعات.",
        "fields_schema": [
            {"name": "items_included", "label": "العناصر المشمولة", "kind": "text", "required": True},
            {"name": "delivery", "label": "التوصيل متوفر", "kind": "bool"},
        ],
    },
    {
        "slug": "sound-lighting",
        "name": "الصوت والإضاءة",
        "icon": "bi-speaker",
        "description": "أنظمة صوت وإضاءة وتجهيزات فنية.",
        "fields_schema": [
            {"name": "equipment", "label": "المعدات", "kind": "text", "required": True},
            {"name": "technicians_count", "label": "عدد الفنيين", "kind": "int"},
            {"name": "setup_hours", "label": "مدة التركيب (ساعات)", "kind": "decimal"},
        ],
    },
]


class Command(BaseCommand):
    help = "Seed the initial service categories (safe to run many times; never edits existing ones)."

    @transaction.atomic
    def handle(self, *args, **options):
        created = 0
        existing = 0
        for order, data in enumerate(CATEGORIES, start=1):
            validate_fields_schema(data["fields_schema"])
            _, was_created = Category.objects.get_or_create(
                slug=data["slug"],
                defaults={
                    "name": data["name"],
                    "icon": data["icon"],
                    "description": data["description"],
                    "fields_schema": data["fields_schema"],
                    "order": order,
                },
            )
            if was_created:
                created += 1
            else:
                existing += 1
        self.stdout.write(
            self.style.SUCCESS(f"Created {created} categories, {existing} already existed.")
        )
