from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .serializers import (
    GENERIC_AUTH_ERROR,
    LoginSerializer,
    PasswordConfirmSerializer,
    PasswordResetSerializer,
    RegisterSerializer,
)
from .utils import (
    blacklist_refresh_token,
    build_login_payload,
    clear_auth_cookies,
    get_user_from_uidb64,
    refresh_access_token,
    send_activation_email,
    send_password_reset_email,
    set_auth_cookies,
)

User = get_user_model()
LOGOUT_MESSAGE = (
    'Logout successful! All tokens will be deleted. '
    'Refresh token is now invalid.'
)


class RegisterView(APIView):
    """Handles new user registration and sends an activation email."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {'detail': GENERIC_AUTH_ERROR},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user = serializer.save()
        token = send_activation_email(user)
        user_data = {'id': user.id, 'email': user.email}
        return Response(
            {'user': user_data, 'token': token},
            status=status.HTTP_201_CREATED,
        )


class ActivateAccountView(APIView):
    """Activates a user account via uidb64 and token from the email link."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, uidb64, token):
        user = get_user_from_uidb64(uidb64)
        if not user or not default_token_generator.check_token(user, token):
            return Response(
                {'error': 'Activation failed.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user.is_active = True
        user.save(update_fields=['is_active'])
        return Response(
            {'message': 'Account successfully activated.'},
            status=status.HTTP_200_OK,
        )


class LoginView(APIView):
    """Authenticates a user and attaches HttpOnly JWT cookies."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {'detail': GENERIC_AUTH_ERROR},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user = serializer.validated_data['user']
        refresh = RefreshToken.for_user(user)
        response = Response(
            build_login_payload(user),
            status=status.HTTP_200_OK,
        )
        return set_auth_cookies(
            response, str(refresh.access_token), str(refresh)
        )


class LogoutView(APIView):
    """Blacklists the refresh token and clears authentication cookies."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        raw_token = request.COOKIES.get('refresh_token')
        if not raw_token:
            return Response(
                {'detail': 'Refresh token missing.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        blacklist_refresh_token(raw_token)
        response = Response(
            {'detail': LOGOUT_MESSAGE},
            status=status.HTTP_200_OK,
        )
        return clear_auth_cookies(response)


class CookieTokenRefreshView(APIView):
    """Issues a new access token cookie from a valid refresh cookie."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        raw_token = request.COOKIES.get('refresh_token')
        if not raw_token:
            msg = {'detail': 'Refresh token missing.'}
            return Response(msg, status=status.HTTP_400_BAD_REQUEST)
        access = refresh_access_token(raw_token)
        if not access:
            msg = {'detail': 'Invalid refresh token.'}
            return Response(msg, status=status.HTTP_401_UNAUTHORIZED)
        body = {'detail': 'Token refreshed', 'access': access}
        response = Response(body, status=status.HTTP_200_OK)
        return set_auth_cookies(response, access)


class PasswordResetView(APIView):
    """Sends a password reset email if an account with the email exists."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = PasswordResetSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                serializer.errors, status=status.HTTP_400_BAD_REQUEST
            )
        user = User.objects.filter(
            email__iexact=serializer.validated_data['email']
        ).first()
        if user:
            send_password_reset_email(user)
        msg = {'detail': 'An email has been sent to reset your password.'}
        return Response(msg, status=status.HTTP_200_OK)


class PasswordConfirmView(APIView):
    """Resets the user's password after validating uidb64 and token."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request, uidb64, token):
        user = get_user_from_uidb64(uidb64)
        if not user or not default_token_generator.check_token(user, token):
            msg = {'detail': 'Invalid or expired link.'}
            return Response(msg, status=status.HTTP_400_BAD_REQUEST)
        serializer = PasswordConfirmSerializer(data=request.data)
        if not serializer.is_valid():
            err = serializer.errors
            return Response(err, status=status.HTTP_400_BAD_REQUEST)
        user.set_password(serializer.validated_data['new_password'])
        user.save(update_fields=['password'])
        msg = {'detail': 'Your Password has been successfully reset.'}
        return Response(msg, status=status.HTTP_200_OK)