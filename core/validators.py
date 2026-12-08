"""Attachment validation: extension, size AND real file content (magic bytes), not just the filename."""
import os

from django.conf import settings
from django.core.exceptions import ValidationError

MAGIC = {
    "pdf": [b"%PDF-"],
    "png": [b"\x89PNG\r\n\x1a\n"],
    "jpg": [b"\xff\xd8\xff"],
    "jpeg": [b"\xff\xd8\xff"],
    "webp": [b"RIFF"],
}


def validate_attachment(upload):
    """Allow only small pdf/png/jpg/webp/txt files whose bytes match their extension."""
    ext = os.path.splitext(upload.name)[1].lower().lstrip(".")
    if ext not in settings.ATTACHMENT_EXTENSIONS:
        raise ValidationError("Allowed file types: " + ", ".join(settings.ATTACHMENT_EXTENSIONS) + ".")
    if upload.size > settings.MAX_ATTACHMENT_SIZE_MB * 1024 * 1024:
        raise ValidationError(f"File too large. Maximum size is {settings.MAX_ATTACHMENT_SIZE_MB} MB.")
    head = upload.read(16)
    upload.seek(0)
    if ext == "txt":
        if b"\x00" in head:
            raise ValidationError("This does not look like a text file.")
    elif not any(head.startswith(m) for m in MAGIC[ext]):
        raise ValidationError("The file content does not match its extension.")
