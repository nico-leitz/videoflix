from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes, force_str
from django.utils.html import strip_tags
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()


def build_token_url(user, path_segment):
    """Creates a frontend URL containing uid and token query parameters."""
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    base_url = settings.FRONTEND_URL.rstrip('/')
    return f'{base_url}/{path_segment}?uid={uid}&token={token}', token


def send_html_email(subject, template_name, context, recipient):
    """Renders an HTML template and sends a multipart email."""
    html_body = render_to_string(template_name, context)
    email = EmailMultiAlternatives(
        subject=subject,
        body=strip_tags(html_body),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[recipient],
    )
    email.attach_alternative(html_body, 'text/html')
    email.send(fail_silently=False)


def send_activation_email(user):
    """Sends the account activation email and returns the token."""
    link, token = build_token_url(user, 'pages/auth/activate.html')
    context = {'user': user, 'activation_link': link}
    send_html_email(
        'Confirm your email',
        'emails/activation_email.html',
        context,
        user.email,
    )
    return token


def send_password_reset_email(user):
    """Sends the password reset email with a frontend confirmation link."""
    link, _ = build_token_url(user, 'pages/auth/confirm_password.html')
    context = {'user': user, 'reset_link': link}
    send_html_email(
        'Reset your password',
        'emails/password_reset_email.html',
        context,
        user.email,
    )


def get_user_from_uidb64(uidb64):
    """Decodes a base64 user ID and returns the matching user or None."""
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        return User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        return None


def build_login_payload(user):
    """Formats the JSON response payload expected after login."""
    return {
        'detail': 'Login successful',
        'user': {'id': user.id, 'username': user.email},
    }


def set_auth_cookies(response, access_token, refresh_token=None):
    """Attaches HttpOnly JWT cookies to an HTTP response."""
    cookie_options = {
        'httponly': True,
        'secure': not settings.DEBUG,
        'samesite': 'Lax',
    }
    response.set_cookie('access_token', access_token, **cookie_options)
    if refresh_token:
        response.set_cookie('refresh_token', refresh_token, **cookie_options)
    return response


def clear_auth_cookies(response):
    """Removes access and refresh token cookies from the response."""
    response.delete_cookie('access_token', samesite='Lax')
    response.delete_cookie('refresh_token', samesite='Lax')
    return response


def blacklist_refresh_token(raw_token):
    """Adds the given refresh token to the JWT blacklist if valid."""
    try:
        RefreshToken(raw_token).blacklist()
    except TokenError:
        pass


def refresh_access_token(raw_token):
    """Returns a new access token string for a valid refresh token."""
    try:
        return str(RefreshToken(raw_token).access_token)
    except TokenError:
        return None