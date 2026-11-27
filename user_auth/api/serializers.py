from django.contrib.auth import get_user_model
from rest_framework import serializers

User = get_user_model()
GENERIC_AUTH_ERROR = 'Please check your inputs and try again.'


class RegisterSerializer(serializers.Serializer):
    """Validates registration input and creates an inactive user."""

    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)
    confirmed_password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        if attrs['password'] != attrs['confirmed_password']:
            raise serializers.ValidationError(GENERIC_AUTH_ERROR)
        if User.objects.filter(email__iexact=attrs['email']).exists():
            raise serializers.ValidationError(GENERIC_AUTH_ERROR)
        return attrs

    def create(self, validated_data):
        return User.objects.create_user(
            email=validated_data['email'].lower(),
            password=validated_data['password'],
            is_active=False,
        )

from django.contrib.auth import get_user_model
from rest_framework import serializers

User = get_user_model()
GENERIC_AUTH_ERROR = 'Please check your inputs and try again.'


class RegisterSerializer(serializers.Serializer):
    """Validates registration input and creates an inactive user."""

    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)
    confirmed_password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        if attrs['password'] != attrs['confirmed_password']:
            raise serializers.ValidationError(GENERIC_AUTH_ERROR)
        if User.objects.filter(email__iexact=attrs['email']).exists():
            raise serializers.ValidationError(GENERIC_AUTH_ERROR)
        return attrs

    def create(self, validated_data):
        return User.objects.create_user(
            email=validated_data['email'].lower(),
            password=validated_data['password'],
            is_active=False,
        )


class LoginSerializer(serializers.Serializer):
    """Validates login credentials and verifies the account is active."""

    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        user = User.objects.filter(email__iexact=attrs['email']).first()
        if not user or not user.check_password(attrs['password']):
            raise serializers.ValidationError(GENERIC_AUTH_ERROR)
        if not user.is_active:
            raise serializers.ValidationError(GENERIC_AUTH_ERROR)
        attrs['user'] = user
        return attrs