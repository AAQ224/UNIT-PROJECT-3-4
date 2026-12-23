from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import ServiceImage


@receiver(post_delete, sender=ServiceImage)
def remove_thumbnail(sender, instance, using, **kwargs):
    if instance.thumbnail:
        storage, name = instance.thumbnail.storage, instance.thumbnail.name
        transaction.on_commit(lambda: storage.delete(name), using=using, robust=True)
