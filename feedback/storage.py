"""Attachments live in PRIVATE_MEDIA_ROOT, which is not under any public URL.

They are only downloadable through feedback.views.attachment, which checks ownership.
"""
import os
import uuid

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateStorage(FileSystemStorage):
    def __init__(self):
        super().__init__(location=str(settings.PRIVATE_MEDIA_ROOT), base_url=None)


def attachment_path(instance, filename):
    """Random file name: user-chosen names are never used on disk (prevents path tricks and guessing)."""
    ext = os.path.splitext(filename)[1].lower()
    return f"attachments/{uuid.uuid4().hex}{ext}"
