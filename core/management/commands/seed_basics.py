"""Create the feedback categories from the spec. Safe to run many times (get_or_create)."""
from django.core.management.base import BaseCommand

from feedback.models import Category

CATEGORIES = [
    ("Product", "Quality, features and value of a product"),
    ("Service", "Quality of a service you received"),
    ("Website", "Website design, speed or navigation"),
    ("Customer Support", "Help received from the support team"),
    ("Technical Issue", "Bugs, errors and things that do not work"),
    ("Payment Issue", "Billing, refunds and failed payments"),
    ("General Suggestion", "Ideas to make things better"),
    ("Other", "Anything that does not fit above"),
]


class Command(BaseCommand):
    help = "Seed feedback categories."

    def handle(self, *args, **options):
        for name, desc in CATEGORIES:
            Category.objects.get_or_create(name=name, defaults={"description": desc})
        self.stdout.write("Seeded categories.")
