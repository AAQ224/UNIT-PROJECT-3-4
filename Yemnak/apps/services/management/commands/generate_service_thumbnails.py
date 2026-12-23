from django.core.management.base import BaseCommand, CommandError

from apps.services.models import ServiceImage
from apps.services.thumbnails import generate_thumbnail


class Command(BaseCommand):
    help = "Create missing WebP thumbnails without altering original service images."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        if options["limit"] < 1:
            raise CommandError("--limit must be positive")

        ids = list(
            ServiceImage.objects.filter(thumbnail="")
            .exclude(image="")
            .order_by("pk")
            .values_list("pk", flat=True)[:options["limit"]]
        )

        success = sum(
            1 for pk in ids if generate_thumbnail(pk)
        )

        self.stdout.write(
            f"Thumbnails created: {success}; "
            f"skipped/failed: {len(ids) - success}"
        )