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