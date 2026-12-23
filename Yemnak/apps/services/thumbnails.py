"""Small WebP derivatives; never replace or mutate a user's original image."""
import logging
from io import BytesIO
from uuid import uuid4

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

logger = logging.getLogger(__name__)


def generate_thumbnail(image_id, using="default"):
    from .models import ServiceImage

    queryset = ServiceImage.objects.using(using)
    row = queryset.filter(pk=image_id, thumbnail="").first()
    if row is None or not row.image:
        return False

    original = row.image.name
    storage = row.thumbnail.storage
    destination = None
    try:
        with row.image.open("rb") as source, Image.open(source) as photo:
            # Avoid decoding giant compressed images on the small free server.
            if photo.width * photo.height > 24_000_000:
                raise ValueError("Image too large for thumbnail generation")
            frame = ImageOps.exif_transpose(photo)
            frame.thumbnail((720, 540), Image.Resampling.LANCZOS)
            frame = frame.convert("RGBA" if "A" in frame.getbands() or "transparency" in frame.info else "RGB")
            data = BytesIO()
            frame.save(data, "WEBP", quality=78, method=3)
        destination = storage.save(
            f"services/thumbnails/{uuid4().hex}.webp",
            ContentFile(data.getvalue()),
        )
        # Concurrent edit/delete must not attach a stale thumbnail.
        updated = queryset.filter(pk=image_id, image=original, thumbnail="").update(thumbnail=destination)
        if updated:
            return destination
    except Exception:
        logger.warning("Service thumbnail generation failed (image id %s).", image_id)
    if destination:
        try:
            storage.delete(destination)
        except Exception:
            logger.warning("Temporary thumbnail cleanup failed (image id %s).", image_id)
    return False
