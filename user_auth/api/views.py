from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import GENERIC_AUTH_ERROR, RegisterSerializer
from .utils import send_activation_email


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


from django.contrib.auth.tokens import default_token_generator
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import GENERIC_AUTH_ERROR, RegisterSerializer
from .utils import get_user_from_uidb64, send_activation_email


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

from django.contrib.auth.tokens import default_token_generator
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .serializers import (
    GENERIC_AUTH_ERROR,
    LoginSerializer,
    RegisterSerializer,
)
from .utils import (
    build_login_payload,
    get_user_from_uidb64,
    send_activation_email,
    set_auth_cookies,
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