from io import BytesIO
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image

from .models import ServiceImage
from .test_provider_services import TempMediaMixin, make_provider, add_service
from .thumbnails import generate_thumbnail


class ThumbnailTests(TempMediaMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        _, provider = make_provider("thumbnail_provider")
        cls.service = add_service(provider)

    def upload(self):
        data = BytesIO()
        Image.new("RGB", (1600, 900), "green").save(data, "JPEG")
        return SimpleUploadedFile("original.jpg", data.getvalue(), content_type="image/jpeg")

    def test_new_upload_generates_derivative_after_commit(self):
        with self.captureOnCommitCallbacks(execute=True):
            row = ServiceImage.objects.create(service=self.service, image=self.upload())
        row.refresh_from_db()
        self.assertTrue(row.thumbnail.name.endswith(".webp"))
        self.assertTrue(row.image.storage.exists(row.image.name))
        with row.thumbnail.open("rb") as file, Image.open(file) as image:
            self.assertEqual(image.format, "WEBP")
            self.assertLessEqual(image.width, 720)
            self.assertLessEqual(image.height, 540)
        self.assertFalse(generate_thumbnail(row.pk))
        name = row.thumbnail.name
        storage = row.thumbnail.storage
        with self.captureOnCommitCallbacks(execute=True):
            row.delete()
        self.assertFalse(storage.exists(name))

    def test_missing_file_keeps_original_reference(self):
        row = ServiceImage.objects.create(service=self.service, image="services/images/missing.jpg")
        self.assertFalse(generate_thumbnail(row.pk))
        row.refresh_from_db()
        self.assertFalse(row.thumbnail)
        self.assertTrue(row.card_url.endswith("missing.jpg"))
