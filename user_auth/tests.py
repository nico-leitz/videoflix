from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework import status
from rest_framework.test import APITestCase

User = get_user_model()


class CustomUserModelTests(TestCase):
    """Tests for CustomUserManager and CustomUser string representation."""

    def test_create_user_without_email_raises_value_error(self):
        with self.assertRaises(ValueError):
            User.objects.create_user(email='', password='Password123!')

    def test_create_superuser_sets_flags_and_str_returns_email(self):
        admin = User.objects.create_superuser(
            email='Admin@Example.com',
            password='Password123!',
        )
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.is_active)
        self.assertEqual(admin.email, 'Admin@example.com')
        self.assertEqual(str(admin), 'Admin@example.com')


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend'
)
class UserAuthAPITests(APITestCase):
    """Tests for signup, activation, JWT cookies, and password reset."""

    def setUp(self):
        self.email = 'user@example.com'
        self.password = 'SecurePass123!'
        self.active_user = User.objects.create_user(
            email='active@example.com',
            password=self.password,
            is_active=True,
        )

    def _uid_and_token(self, user):
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        return uid, token

    def _login_active_user(self):
        return self.client.post(
            reverse('login'),
            {'email': self.active_user.email, 'password': self.password},
            format='json',
        )

    def test_register_creates_inactive_user_and_sends_email(self):
        payload = {
            'email': self.email,
            'password': self.password,
            'confirmed_password': self.password,
        }
        res = self.client.post(reverse('register'), payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(email=self.email)
        self.assertFalse(user.is_active)
        self.assertEqual(len(mail.outbox), 1)

    def test_register_mismatched_passwords_returns_bad_request(self):
        payload = {
            'email': self.email,
            'password': self.password,
            'confirmed_password': 'DifferentPassword123!',
        }
        res = self.client.post(reverse('register'), payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_register_duplicate_returns_generic_error(self):
        payload = {
            'email': self.active_user.email,
            'password': self.password,
            'confirmed_password': self.password,
        }
        res = self.client.post(reverse('register'), payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('detail', res.data)

    def test_activate_account_success_and_invalid_token(self):
        user = User.objects.create_user(
            email=self.email, password=self.password, is_active=False
        )
        uid, token = self._uid_and_token(user)
        bad = self.client.get(reverse('activate', args=[uid, 'bad-token']))
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)
        ok = self.client.get(reverse('activate', args=[uid, token]))
        self.assertEqual(ok.status_code, status.HTTP_200_OK)
        user.refresh_from_db()
        self.assertTrue(user.is_active)

    def test_login_sets_httponly_cookies_for_active_user(self):
        res = self._login_active_user()
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn('access_token', res.cookies)
        self.assertIn('refresh_token', res.cookies)
        self.assertTrue(res.cookies['access_token']['httponly'])

    def test_login_rejects_wrong_password(self):
        payload = {'email': self.active_user.email, 'password': 'Wrong123!'}
        res = self.client.post(reverse('login'), payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_rejects_inactive_user(self):
        User.objects.create_user(
            email=self.email, password=self.password, is_active=False
        )
        payload = {'email': self.email, 'password': self.password}
        res = self.client.post(reverse('login'), payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_token_refresh_issues_new_access_cookie(self):
        self._login_active_user()
        res = self.client.post(reverse('token-refresh'))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn('access', res.data)
        self.assertIn('access_token', res.cookies)

    def test_token_refresh_fails_without_cookie(self):
        res = self.client.post(reverse('token-refresh'))
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_logout_fails_without_refresh_cookie(self):
        res = self.client.post(reverse('logout'))
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_logout_blacklists_refresh_token_and_clears_cookies(self):
        login_res = self._login_active_user()
        old_refresh = login_res.cookies['refresh_token'].value
        logout_res = self.client.post(reverse('logout'))
        self.assertEqual(logout_res.status_code, status.HTTP_200_OK)
        self.client.cookies['refresh_token'] = old_refresh
        refresh_res = self.client.post(reverse('token-refresh'))
        self.assertEqual(refresh_res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_password_reset_sends_email_without_leaking_existence(self):
        url = reverse('password-reset')
        known = self.client.post(
            url, {'email': self.active_user.email}, format='json'
        )
        unknown = self.client.post(
            url, {'email': 'nobody@example.com'}, format='json'
        )
        self.assertEqual(known.status_code, status.HTTP_200_OK)
        self.assertEqual(unknown.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)

    def test_password_reset_rejects_invalid_email_format(self):
        res = self.client.post(
            reverse('password-reset'), {'email': 'not-an-email'}, format='json'
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_password_confirm_updates_password(self):
        uid, token = self._uid_and_token(self.active_user)
        url = reverse('password-confirm', args=[uid, token])
        payload = {
            'new_password': 'NewPassword123!',
            'confirm_password': 'NewPassword123!',
        }
        res = self.client.post(url, payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.active_user.refresh_from_db()
        self.assertTrue(self.active_user.check_password('NewPassword123!'))

    def test_password_confirm_rejects_mismatched_passwords(self):
        uid, token = self._uid_and_token(self.active_user)
        url = reverse('password-confirm', args=[uid, token])
        payload = {
            'new_password': 'NewPassword123!',
            'confirm_password': 'OtherPassword123!',
        }
        res = self.client.post(url, payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_password_confirm_rejects_invalid_token(self):
        uid, _ = self._uid_and_token(self.active_user)
        url = reverse('password-confirm', args=[uid, 'invalid-token'])
        payload = {
            'new_password': 'NewPassword123!',
            'confirm_password': 'NewPassword123!',
        }
        res = self.client.post(url, payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)