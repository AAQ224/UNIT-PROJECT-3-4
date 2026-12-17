
from apps.services.models import Category


def ensure_booking_test_categories():
    """
    Ensure the required booking test categories exist.

    TransactionTestCase flushes database tables between
    tests, including data created by data migrations.

    Explicit fixture creation avoids depending on
    serialized rollback or test execution order.
    """

    category, _created = Category.objects.get_or_create(
        slug="photography",
        defaults={
            "name": "التصوير",
            "icon": "bi-camera",
            "description": "",
            "fields_schema": [],
            "is_active": True,
            "order": 0,
        },
    )

    return category
