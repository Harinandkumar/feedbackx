from django.urls import reverse

from .helpers import BaseTestCase


class HomePageTests(BaseTestCase):
    def test_empty_database_shows_honest_zero_values(self):
        r = self.client.get(reverse("core:home"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["stats"]["total"], 0)
        self.assertEqual(r.context["stats"]["avg_rating"], "n/a")
        self.assertEqual(r.context["stats"]["positive_pct"], "n/a")
        self.assertContains(r, "No feedback yet")

    def test_stats_come_from_real_records(self):
        fb = self.make_feedback(rating=4)
        r = self.client.get(reverse("core:home"))
        self.assertEqual(r.context["stats"]["total"], 1)
        self.assertEqual(r.context["stats"]["avg_rating"], "4.0 / 5")
        self.assertNotContains(r, "No feedback yet")

    def test_required_sections_and_ctas(self):
        r = self.client.get(reverse("core:home"))
        for text in ["Submit Feedback", "Track a Complaint", "AI-powered insights", "How FeedBackX works",
                     "Frequently asked questions", "Benefits for users", "Benefits for administrators",
                     "AI gives suggestions. People make the final decisions."]:
            self.assertContains(r, text)
