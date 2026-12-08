from django.urls import reverse

from accounts.models import User
from .helpers import PASSWORD, BaseTestCase


class AuthTests(BaseTestCase):
    def test_register_creates_normal_user_with_hashed_password(self):
        r = self.client.post(reverse("accounts:register"), {"full_name": "New Person", "email": "New@Example.com",
                                                            "password1": PASSWORD, "password2": PASSWORD})
        self.assertRedirects(r, reverse("dashboard:home"), fetch_redirect_response=False)
        u = User.objects.get(email="new@example.com")
        self.assertEqual(u.role, "user")
        self.assertNotEqual(u.password, PASSWORD)
        self.assertTrue(u.check_password(PASSWORD))

    def test_register_cannot_choose_admin_role(self):
        self.client.post(reverse("accounts:register"), {"full_name": "Sneaky", "email": "s@example.com", "role": "admin",
                                                        "password1": PASSWORD, "password2": PASSWORD})
        self.assertEqual(User.objects.get(email="s@example.com").role, "user")

    def test_register_validates_passwords(self):
        r = self.client.post(reverse("accounts:register"), {"full_name": "A B", "email": "x@example.com", "password1": PASSWORD, "password2": "different"})
        self.assertContains(r, "Passwords do not match")
        r = self.client.post(reverse("accounts:register"), {"full_name": "A B", "email": "y@example.com", "password1": "12345678", "password2": "12345678"})
        self.assertFalse(User.objects.filter(email="y@example.com").exists())

    def test_duplicate_email_rejected(self):
        r = self.client.post(reverse("accounts:register"), {"full_name": "Dup", "email": "USER@example.com", "password1": PASSWORD, "password2": PASSWORD})
        self.assertContains(r, "already exists")

    def test_login_logout(self):
        r = self.client.post(reverse("accounts:login"), {"email": "user@example.com", "password": PASSWORD})
        self.assertRedirects(r, reverse("dashboard:home"), fetch_redirect_response=False)
        self.assertIn("_auth_user_id", self.client.session)
        self.client.post(reverse("accounts:logout"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_wrong_password(self):
        r = self.client.post(reverse("accounts:login"), {"email": "user@example.com", "password": "nope"})
        self.assertContains(r, "Invalid email or password")

    def test_login_lockout_after_failures(self):
        for _ in range(5):
            self.client.post(reverse("accounts:login"), {"email": "user@example.com", "password": "bad"})
        r = self.client.post(reverse("accounts:login"), {"email": "user@example.com", "password": PASSWORD})
        self.assertContains(r, "Too many failed attempts")

    def test_open_redirect_is_blocked(self):
        r = self.client.post(reverse("accounts:login"), {"email": "user@example.com", "password": PASSWORD, "next": "https://evil.example/"})
        self.assertRedirects(r, reverse("dashboard:home"), fetch_redirect_response=False)

    def test_profile_update(self):
        self.login(self.user)
        self.client.post(reverse("accounts:profile"), {"full_name": "Renamed User", "phone": "+91 98765 43210"})
        self.user.refresh_from_db()
        self.assertEqual(self.user.full_name, "Renamed User")

    def test_password_reset_page(self):
        self.assertEqual(self.client.get(reverse("accounts:password_reset")).status_code, 200)


class AccessTests(BaseTestCase):
    def test_anonymous_redirected_to_login(self):
        for name in ["feedback:submit", "feedback:mine", "dashboard:user", "dashboard:admin", "dashboard:manage_list", "ai:analytics", "notifications:list"]:
            r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 302, name)
            self.assertIn("/accounts/login/", r["Location"])

    def test_normal_user_cannot_open_admin_pages(self):
        self.login(self.user)
        fb = self.make_feedback()
        for url in [reverse("dashboard:admin"), reverse("dashboard:manage_list"), reverse("dashboard:manage_detail", args=[fb.tracking_id]),
                    reverse("ai:analytics"), reverse("ai:assistant")]:
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_normal_user_cannot_post_admin_actions(self):
        self.login(self.user)
        fb = self.make_feedback()
        for url in [reverse("dashboard:manage_status", args=[fb.tracking_id]), reverse("dashboard:manage_reply", args=[fb.tracking_id]),
                    reverse("ai:response", args=[fb.tracking_id]), reverse("ai:summarize")]:
            self.assertEqual(self.client.post(url, {"status": "resolved", "message": "hi there"}).status_code, 403, url)
        fb.refresh_from_db()
        self.assertEqual(fb.status, "pending")

    def test_home_pages_public(self):
        for name in ["core:home", "core:about", "core:contact", "accounts:login", "accounts:register"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_dashboard_redirects_by_role(self):
        self.login(self.user)
        self.assertRedirects(self.client.get(reverse("dashboard:home")), reverse("dashboard:user"), fetch_redirect_response=False)
        self.login(self.admin)
        self.assertRedirects(self.client.get(reverse("dashboard:home")), reverse("dashboard:admin"), fetch_redirect_response=False)
