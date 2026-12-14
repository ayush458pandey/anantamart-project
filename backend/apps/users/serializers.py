from rest_framework import serializers
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from .models import Address, UserProfile, is_valid_gst_number, normalize_gst_number


class AddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = Address
        fields = ['id', 'name', 'phone_number', 'street_address', 'city', 
                  'state', 'pincode', 'address_type', 'is_default']
        read_only_fields = ['id']


class UserProfileSerializer(serializers.ModelSerializer):
    """Writable profile serializer.

    `gst_number` is validated here rather than relying on the model's
    `clean()`, because `ProfileView` writes through `setattr` + `save()` and
    never runs model validation.
    """
    gst_number = serializers.CharField(
        required=False, allow_blank=True, max_length=15
    )

    class Meta:
        model = UserProfile
        fields = ['gst_number', 'phone_number', 'business_name']

    def validate_gst_number(self, value):
        normalized = normalize_gst_number(value)
        if normalized and not is_valid_gst_number(normalized):
            raise serializers.ValidationError(
                'Invalid GST number format. Expected 15 characters, '
                'e.g. 22AAAAA0000A1Z5.'
            )
        return normalized

    def validate_phone_number(self, value):
        value = (value or '').strip()
        if value and not value.lstrip('+').isdigit():
            raise serializers.ValidationError('Phone number must contain digits only.')
        return value


class UserSerializer(serializers.ModelSerializer):
    profile = UserProfileSerializer(read_only=True)

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'is_staff', 'profile']
        read_only_fields = ['id', 'is_staff']


class RegisterSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(required=True)
    password = serializers.CharField(write_only=True)
    password2 = serializers.CharField(write_only=True)
    
    class Meta:
        model = User
        fields = ['username', 'email', 'password', 'password2', 'first_name', 'last_name']
    
    def validate(self, data):
        if data['password'] != data['password2']:
            raise serializers.ValidationError("Passwords don't match")
        
        if User.objects.filter(email=data['email']).exists():
            raise serializers.ValidationError("Email already exists")

        # Run Django's configured AUTH_PASSWORD_VALIDATORS (length, common
        # passwords, all-numeric, similarity to the username/email).
        try:
            validate_password(data['password'], user=User(**{
                'username': data.get('username', ''),
                'email': data.get('email', ''),
                'first_name': data.get('first_name', ''),
                'last_name': data.get('last_name', ''),
            }))
        except DjangoValidationError as exc:
            raise serializers.ValidationError({'password': list(exc.messages)})
        
        return data
    
    def create(self, validated_data):
        validated_data.pop('password2')
        user = User.objects.create_user(
            username=validated_data['username'],
            email=validated_data['email'],
            password=validated_data['password'],
            first_name=validated_data.get('first_name', ''),
            last_name=validated_data.get('last_name', '')
        )
        return user