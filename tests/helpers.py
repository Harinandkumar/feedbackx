from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from feedback.models import Category, Feedback

User = get_user_model()
PASSWORD = "Str0ng-Pass-123"


class BaseTestCase(TestCase):
    """Creates categories, one normal user, one other user and one admin before every test."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_basics", verbosity=0)
        cls.user = User.objects.create_user(email="user@example.com", password=PASSWORD, full_name="Test User")
        cls.other = User.objects.create_user(email="other@example.com", password=PASSWORD, full_name="Other Person")
        cls.admin = User.objects.create_user(email="admin@example.com", password=PASSWORD, full_name="Admin Boss", role="admin")
        cls.cat = Category.objects.get(name="Service")
        cls.cat2 = Category.objects.get(name="Payment Issue")

    def setUp(self):
        from django.core.cache import cache
        cache.clear()  # login lockout counters live in the cache; start every test clean
        super().setUp()

    def make_feedback(self, user=None, **kw):
        data = dict(user=user or self.user, subject="Slow response from support", description="The support team took three days to answer my question.",
                    category=self.cat, rating=2, feedback_type="complaint")
        data.update(kw)
        return Feedback.objects.create(**data)

    def login(self, who):
        self.client.force_login(who)
