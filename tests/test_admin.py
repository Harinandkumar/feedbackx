from datetime import timedelta
from unittest import mock

from django.urls import reverse
from django.utils import timezone

from ai_services.services import gemini_client
from dashboard.filters import filter_feedback
from feedback.models import Feedback, FeedbackAnalysis, FeedbackReply
from notifications.models import Notification
from .helpers import BaseTestCase


class AdminWorkflowTests(BaseTestCase):
    def setUp(self):
        super().setUp()
        self.login(self.admin)
        self.fb = self.make_feedback()

    def test_admin_views_all_feedback(self):
        self.make_feedback(user=self.other, subject="Another user's feedback")
        r = self.client.get(reverse("dashboard:manage_list"))
        self.assertEqual(r.context["total"], 2)
        self.assertEqual(self.client.get(reverse("dashboard:manage_detail", args=[self.fb.tracking_id])).status_code, 200)

    def test_admin_reply_notifies_user_and_moves_to_in_progress(self):
        r = self.client.post(reverse("dashboard:manage_reply", args=[self.fb.tracking_id]), {"message": "Thanks, we are checking this."})
        self.assertEqual(r.status_code, 302)
        reply = FeedbackReply.objects.get()
        self.assertEqual((reply.admin, reply.feedback, reply.ai_assisted), (self.admin, self.fb, False))
        self.fb.refresh_from_db()
        self.assertEqual(self.fb.status, "in_progress")
        self.assertTrue(Notification.objects.filter(user=self.user, notification_type="reply").exists())

    def test_multiple_replies_and_edit(self):
        url = reverse("dashboard:manage_reply", args=[self.fb.tracking_id])
        self.client.post(url, {"message": "First reply here."})
        self.client.post(url, {"message": "Second reply here.", "status": "resolved"})
        self.assertEqual(self.fb.replies.count(), 2)
        first = self.fb.replies.first()
        self.client.post(reverse("dashboard:manage_reply_edit", args=[self.fb.tracking_id, first.pk]), {"message": "First reply, edited."})
        first.refresh_from_db()
        self.assertEqual(first.message, "First reply, edited.")

    def test_empty_reply_rejected(self):
        self.client.post(reverse("dashboard:manage_reply", args=[self.fb.tracking_id]), {"message": "   "})
        self.assertEqual(FeedbackReply.objects.count(), 0)

    def test_status_update_and_resolved_notification(self):
        self.client.post(reverse("dashboard:manage_status", args=[self.fb.tracking_id]), {"status": "resolved"})
        self.fb.refresh_from_db()
        self.assertEqual(self.fb.status, "resolved")
        self.assertTrue(Notification.objects.filter(user=self.user, notification_type="resolved").exists())
        self.client.post(reverse("dashboard:manage_status", args=[self.fb.tracking_id]), {"status": "bogus"})
        self.fb.refresh_from_db()
        self.assertEqual(self.fb.status, "resolved")

    def test_priority_override_survives_reanalysis(self):
        from ai_services.services import analyze_feedback
        self.client.post(reverse("dashboard:manage_priority", args=[self.fb.tracking_id]), {"priority": "critical"})
        analyze_feedback(self.fb)
        self.fb.refresh_from_db()
        self.assertEqual((self.fb.suggested_priority, self.fb.priority_overridden), ("critical", True))

    def test_admin_edit_and_delete(self):
        self.client.post(reverse("dashboard:manage_edit", args=[self.fb.tracking_id]), {
            "subject": "Edited by admin ok", "category": self.cat.pk, "feedback_type": "complaint", "rating": "3", "description": "x" * 30})
        self.fb.refresh_from_db()
        self.assertEqual(self.fb.rating, 3)
        self.client.post(reverse("dashboard:manage_delete", args=[self.fb.tracking_id]))
        self.assertFalse(Feedback.objects.filter(pk=self.fb.pk).exists())

    def test_admin_dashboard_numbers_are_real(self):
        self.make_feedback(rating=5, feedback_type="appreciation", status="resolved")
        for fb in Feedback.objects.all():
            FeedbackAnalysis.objects.create(feedback=fb, sentiment="positive" if fb.rating > 3 else "negative")
        r = self.client.get(reverse("dashboard:admin"))
        s, charts = r.context["stats"], r.context["charts"]
        self.assertEqual((s["total"], s["positive"], s["negative"], s["pending_complaints"]), (2, 1, 1, 1))
        self.assertEqual(sum(charts["over_time"]["data"]), 2)
        self.assertEqual(charts["rating"]["data"], [0, 1, 0, 0, 1])
        self.assertEqual(len(charts["over_time"]["labels"]), 30)


class FilterTests(BaseTestCase):
    def setUp(self):
        super().setUp()
        self.a = self.make_feedback(subject="Payment failed twice", category=self.cat2, rating=1, status="pending")
        self.b = self.make_feedback(user=self.other, subject="Lovely support team", rating=5, feedback_type="appreciation", status="resolved")
        old = self.make_feedback(subject="Very old complaint")
        Feedback.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=60))
        self.old = old

    def ids(self, **params):
        return {f.pk for f in filter_feedback(params)}

    def test_search_subject_user_and_tracking(self):
        self.assertEqual(self.ids(q="payment"), {self.a.pk})
        self.assertEqual(self.ids(q="Other Person"), {self.b.pk})
        self.assertEqual(self.ids(q=self.b.tracking_id.lower()), {self.b.pk})
        self.assertEqual(self.ids(q="other@example"), {self.b.pk})

    def test_filters(self):
        self.assertEqual(self.ids(category=str(self.cat2.pk)), {self.a.pk})
        self.assertEqual(self.ids(rating="5"), {self.b.pk})
        self.assertEqual(self.ids(type="appreciation"), {self.b.pk})
        self.assertEqual(self.ids(status="resolved"), {self.b.pk})

    def test_sentiment_and_priority_filters(self):
        FeedbackAnalysis.objects.create(feedback=self.a, sentiment="negative")
        Feedback.objects.filter(pk=self.a.pk).update(suggested_priority="high")
        self.assertEqual(self.ids(sentiment="negative"), {self.a.pk})
        self.assertEqual(self.ids(priority="high"), {self.a.pk})

    def test_date_filter(self):
        d = (timezone.now() - timedelta(days=30)).date().isoformat()
        self.assertNotIn(self.old.pk, self.ids(date_from=d))
        self.assertEqual(self.ids(date_to=d), {self.old.pk})

    def test_sorting_and_invalid_values_ignored(self):
        newest = list(filter_feedback({"sort": "newest"}))
        oldest = list(filter_feedback({"sort": "oldest"}))
        self.assertEqual(newest[0].pk, self.b.pk)
        self.assertEqual(oldest[0].pk, self.old.pk)
        self.assertEqual(len(self.ids(rating="99", status="zzz", category="abc", date_from="not-a-date")), 3)

    def test_pagination(self):
        for i in range(15):
            self.make_feedback(subject=f"Bulk feedback number {i}")
        self.login(self.admin)
        r = self.client.get(reverse("dashboard:manage_list"))
        self.assertEqual(len(r.context["page"]), 12)
        self.assertTrue(r.context["page"].has_next())
        r2 = self.client.get(reverse("dashboard:manage_list") + "?page=2")
        self.assertEqual(len(r2.context["page"]), 6)
