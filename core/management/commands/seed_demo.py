"""Optional demo data for screenshots and local demos. Every record is labelled "(Demo)".

Never run automatically on deploy. Usage: python manage.py seed_demo
"""
import random
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from ai_services.services import analyze_feedback
from feedback.models import Category, Feedback, FeedbackReply

User = get_user_model()

SAMPLES = [
    ("Support answered within minutes", "The support team solved my problem very quickly. Excellent service and very polite staff.", "Customer Support", 5, "appreciation"),
    ("Payment failed but money deducted", "My payment failed at checkout but the amount was deducted from my account. Please refund it.", "Payment Issue", 1, "complaint"),
    ("Website is slow on mobile", "The pages take more than ten seconds to load on my phone, and the menu is hard to use.", "Website", 2, "complaint"),
    ("Please add dark mode", "It would be great to have a dark mode option for night time use.", "General Suggestion", 4, "suggestion"),
    ("Delivery was delayed twice", "My order arrived five days late and nobody informed me about the delay.", "Service", 2, "complaint"),
    ("Product quality is good", "The product works as described and the build quality is better than I expected.", "Product", 4, "appreciation"),
    ("Cannot login after update", "After the latest update I cannot login. The page keeps showing an error message.", "Technical Issue", 1, "complaint"),
    ("Okay experience overall", "Nothing special. The service was fine but the waiting time was a bit long.", "Service", 3, "general"),
]


class Command(BaseCommand):
    help = "Create labelled demo users and feedback for local demos."

    def handle(self, *args, **options):
        call_command("seed_basics", verbosity=0)
        users = []
        for i, name in enumerate(["Asha Kumari", "Ravi Singh", "Neha Verma"], 1):
            u, _ = User.objects.get_or_create(email=f"demo.user{i}@feedbackx.example", defaults={"full_name": name + " (Demo)"})
            if not u.has_usable_password():
                u.set_unusable_password()
                u.save()
            users.append(u)
        admin, _ = User.objects.get_or_create(email="demo.admin@feedbackx.example", defaults={"full_name": "Demo Admin", "role": "admin"})
        rnd = random.Random(7)
        for n in range(24):
            subj, text, cat, rating, ftype = SAMPLES[n % len(SAMPLES)]
            fb = Feedback.objects.create(user=users[n % 3], subject=f"{subj} (Demo)", description=text, rating=rating, feedback_type=ftype,
                                         category=Category.objects.get(name=cat),
                                         status=rnd.choice(["pending", "pending", "in_progress", "resolved", "rejected"]))
            Feedback.objects.filter(pk=fb.pk).update(created_at=timezone.now() - timedelta(days=rnd.randint(0, 28), hours=rnd.randint(0, 20)))
            analyze_feedback(fb)
            if fb.status in ("in_progress", "resolved"):
                FeedbackReply.objects.create(feedback=fb, admin=admin, message="Hello,\n\nThank you for your feedback. We are looking into it.\n\nRegards,\nThe FeedBackX Team")
        self.stdout.write("Demo data created (all records are labelled Demo).")
