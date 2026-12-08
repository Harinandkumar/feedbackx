from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError
from django.test import override_settings
from django.urls import reverse
import tempfile

from feedback.models import Feedback, FeedbackAnalysis
from notifications.models import Notification
from .helpers import BaseTestCase

VALID = {"subject": "Support was very slow", "category": "", "feedback_type": "complaint", "rating": "2",
         "description": "The support team took three days to answer my simple question."}


class SubmitTests(BaseTestCase):
    def post(self, **over):
        data = dict(VALID, category=self.cat.pk)
        data.update(over)
        return self.client.post(reverse("feedback:submit"), data)

    def test_submit_creates_feedback_with_tracking_id_and_analysis(self):
        self.login(self.user)
        r = self.post()
        fb = Feedback.objects.get()
        self.assertRedirects(r, fb.get_absolute_url(), fetch_redirect_response=False)
        self.assertRegex(fb.tracking_id, r"^FBX-[A-Z2-9]{8}$")
        self.assertEqual(fb.user, self.user)
        self.assertEqual(fb.analysis.source, "rules")  # no API key in tests -> labelled fallback
        self.assertTrue(Notification.objects.filter(user=self.user, notification_type="submitted").exists())
        self.assertTrue(Notification.objects.filter(user=self.admin, notification_type="new_feedback").exists())
        self.assertTrue(Notification.objects.filter(user=self.admin, notification_type="complaint").exists())

    def test_tracking_ids_unique(self):
        ids = {self.make_feedback().tracking_id for _ in range(30)}
        self.assertEqual(len(ids), 30)

    def test_rating_validation(self):
        self.login(self.user)
        for bad in ["0", "6", "abc", ""]:
            self.post(rating=bad)
        self.assertEqual(Feedback.objects.count(), 0)
        fb = Feedback(user=self.user, subject="x" * 10, description="y" * 30, category=self.cat, rating=9)
        with self.assertRaises(ValidationError):
            fb.full_clean()

    def test_empty_and_short_fields_rejected(self):
        self.login(self.user)
        self.post(subject="  ", description="")
        self.post(subject="abc")
        self.post(description="too short")
        self.assertEqual(Feedback.objects.count(), 0)

    def test_attachment_validation(self):
        self.login(self.user)
        r = self.post(attachment=SimpleUploadedFile("evil.exe", b"MZ....", content_type="application/octet-stream"))
        self.assertContains(r, "Allowed file types")
        r = self.post(attachment=SimpleUploadedFile("fake.pdf", b"not really a pdf", content_type="application/pdf"))
        self.assertContains(r, "does not match")
        big = SimpleUploadedFile("big.pdf", b"%PDF-" + b"0" * (3 * 1024 * 1024), content_type="application/pdf")
        self.assertContains(self.post(attachment=big), "too large")
        self.assertEqual(Feedback.objects.count(), 0)

    def test_valid_attachment_saved_privately_and_protected(self):
        with tempfile.TemporaryDirectory() as tmp, override_settings(PRIVATE_MEDIA_ROOT=tmp):
            from feedback.storage import PrivateStorage
            Feedback._meta.get_field("attachment").storage = PrivateStorage()
            self.login(self.user)
            self.post(attachment=SimpleUploadedFile("note.txt", b"hello attachment", content_type="text/plain"))
            fb = Feedback.objects.get()
            self.assertTrue(fb.attachment.name.startswith("attachments/"))
            self.assertNotIn("note", fb.attachment.name)  # random name
            url = reverse("feedback:attachment", args=[fb.tracking_id])
            self.assertEqual(self.client.get(url).status_code, 200)
            self.login(self.other)
            self.assertEqual(self.client.get(url).status_code, 403)
            self.login(self.admin)
            self.assertEqual(self.client.get(url).status_code, 200)

    def test_inactive_category_not_selectable(self):
        self.cat.is_active = False
        self.cat.save()
        self.login(self.user)
        self.post()
        self.assertEqual(Feedback.objects.count(), 0)


class OwnershipTests(BaseTestCase):
    def test_user_sees_only_own_feedback(self):
        mine, theirs = self.make_feedback(), self.make_feedback(user=self.other, subject="Other person's secret subject")
        self.login(self.user)
        r = self.client.get(reverse("feedback:mine"))
        self.assertContains(r, mine.tracking_id)
        self.assertNotContains(r, theirs.tracking_id)

    def test_cannot_open_edit_delete_others(self):
        theirs = self.make_feedback(user=self.other)
        self.login(self.user)
        self.assertEqual(self.client.get(reverse("feedback:detail", args=[theirs.tracking_id])).status_code, 403)
        self.assertEqual(self.client.get(reverse("feedback:edit", args=[theirs.tracking_id])).status_code, 404)
        self.assertEqual(self.client.post(reverse("feedback:delete", args=[theirs.tracking_id])).status_code, 404)
        self.assertTrue(Feedback.objects.filter(pk=theirs.pk).exists())

    def test_edit_own_pending(self):
        fb = self.make_feedback()
        self.login(self.user)
        self.client.post(reverse("feedback:edit", args=[fb.tracking_id]), {
            "subject": "Updated subject line", "category": self.cat.pk, "feedback_type": "complaint", "rating": "1",
            "description": "Updated description that is long enough to pass."})
        fb.refresh_from_db()
        self.assertEqual(fb.subject, "Updated subject line")
        self.assertEqual(fb.rating, 1)

    def test_edit_and_delete_locked_after_reply(self):
        fb = self.make_feedback()
        self.client.force_login(self.admin)
        self.client.post(reverse("dashboard:manage_reply", args=[fb.tracking_id]), {"message": "We are on it."})
        self.login(self.user)
        self.assertRedirects(self.client.get(reverse("feedback:edit", args=[fb.tracking_id])), fb.get_absolute_url(), fetch_redirect_response=False)
        self.client.post(reverse("feedback:delete", args=[fb.tracking_id]))
        self.assertTrue(Feedback.objects.filter(pk=fb.pk).exists())

    def test_delete_own_pending(self):
        fb = self.make_feedback()
        self.login(self.user)
        self.client.post(reverse("feedback:delete", args=[fb.tracking_id]))
        self.assertFalse(Feedback.objects.filter(pk=fb.pk).exists())

    def test_user_dashboard_stats(self):
        self.make_feedback(rating=4, status="pending")
        self.make_feedback(rating=2, status="resolved")
        self.make_feedback(user=self.other, rating=5)
        self.login(self.user)
        stats = self.client.get(reverse("dashboard:user")).context["stats"]
        self.assertEqual((stats["total"], stats["pending"], stats["resolved"], stats["in_progress"]), (2, 1, 1, 0))
        self.assertEqual(stats["avg"], 3)

    def test_user_does_not_see_priority(self):
        fb = self.make_feedback(suggested_priority="critical")
        FeedbackAnalysis.objects.create(feedback=fb, sentiment="negative", priority="critical", priority_explanation="SECRET-PRIORITY-REASON")
        self.login(self.user)
        self.assertNotContains(self.client.get(fb.get_absolute_url()), "SECRET-PRIORITY-REASON")


class NotificationTests(BaseTestCase):
    def test_mark_read_and_all(self):
        from notifications.services import notify
        a, b = notify(self.user, "system", "one"), notify(self.user, "system", "two")
        notify(self.other, "system", "not mine")
        self.login(self.user)
        self.client.post(reverse("notifications:read", args=[a.pk]))
        a.refresh_from_db()
        self.assertTrue(a.is_read)
        self.client.post(reverse("notifications:read_all"))
        self.assertEqual(self.user.notifications.filter(is_read=False).count(), 0)
        self.assertEqual(self.other.notifications.filter(is_read=False).count(), 1)

    def test_cannot_read_others_notification(self):
        from notifications.services import notify
        n = notify(self.other, "system", "private")
        self.login(self.user)
        self.assertEqual(self.client.post(reverse("notifications:read", args=[n.pk])).status_code, 404)
