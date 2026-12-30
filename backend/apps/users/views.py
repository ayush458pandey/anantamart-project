from rest_framework import viewsets, status, serializers
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.decorators import api_view, permission_classes
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes, force_str
from django.core.mail import send_mail
from django.conf import settings
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests
from .models import Address, UserProfile
from .serializers import (
    AddressSerializer,
    UserSerializer,
    UserProfileSerializer,
    RegisterSerializer,
)


def _refresh_cookie_settings():
    return getattr(settings, 'REFRESH_TOKEN_COOKIE', {
        'key': 'refresh_token',
        'path': '/api/',
        'samesite': 'Lax',
        'secure': not settings.DEBUG,
    })


def set_refresh_cookie(response, refresh_token):
    """Attach the refresh token as an HttpOnly cookie.

    HttpOnly keeps it out of reach of any script on the page, which is the
    whole point: a token in localStorage is readable by any injected script.
    """
    cfg = _refresh_cookie_settings()
    response.set_cookie(
        cfg['key'],
        str(refresh_token),
        max_age=int(settings.SIMPLE_JWT['REFRESH_TOKEN_LIFETIME'].total_seconds()),
        path=cfg['path'],
        secure=cfg['secure'],
        httponly=True,
        samesite=cfg['samesite'],
    )
    return response


def clear_refresh_cookie(response):
    cfg = _refresh_cookie_settings()
    response.delete_cookie(
        cfg['key'],
        path=cfg['path'],
        samesite=cfg['samesite'],
    )
    return response


class CookieTokenObtainPairView(TokenObtainPairView):
    """Login: return the access token in the body, the refresh token in a cookie."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        refresh = response.data.pop('refresh', None)
        if refresh:
            set_refresh_cookie(response, refresh)
        return response


class CookieTokenRefreshView(TokenRefreshView):
    """Refresh: read the refresh token from the cookie, never from the body."""

    def post(self, request, *args, **kwargs):
        refresh = request.data.get('refresh') or request.COOKIES.get(
            _refresh_cookie_settings()['key']
        )
        if not refresh:
            return Response(
                {'detail': 'Refresh token missing.'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        serializer = self.get_serializer(data={'refresh': refresh})
        try:
            serializer.is_valid(raise_exception=True)
        except TokenError as exc:
            response = Response({'detail': str(exc)}, status=status.HTTP_401_UNAUTHORIZED)
            return clear_refresh_cookie(response)

        response = Response(serializer.validated_data, status=status.HTTP_200_OK)
        # Re-issue the cookie so its max_age tracks the token's own lifetime.
        set_refresh_cookie(response, refresh)
        return response


class LogoutView(APIView):
    """Clear the refresh cookie so the browser stops presenting it."""

    permission_classes = [AllowAny]

    def post(self, request):
        response = Response({'message': 'Signed out.'}, status=status.HTTP_200_OK)
        return clear_refresh_cookie(response)


# --- CRITICAL FIX: The specific API endpoint the frontend is calling ---
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_addresses(request):
    try:
        # Get all addresses for this user
        addresses = Address.objects.filter(user=request.user)
        # many=True ensures we return a LIST (Array), not a single object
        serializer = AddressSerializer(addresses, many=True)
        return Response(serializer.data)
    except Exception as e:
        return Response({'error': str(e)}, status=500)

# Address ViewSet (Kept for compatibility)
class AddressViewSet(viewsets.ModelViewSet):
    serializer_class = AddressSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        return Address.objects.filter(user=self.request.user)
    
    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

# Register View
class RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'register'

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        if serializer.is_valid():
            user = serializer.save()
            return Response({
                'user': {
                    'id': user.id,
                    'username': user.username,
                    'email': user.email,
                },
                'message': 'User registered successfully'
            }, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

# Profile View — now supports nested profile (GST, phone, business_name)
class ProfileView(APIView):
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        # Ensure profile exists
        UserProfile.objects.get_or_create(user=request.user)
        serializer = UserSerializer(request.user)
        return Response(serializer.data)
    
    def put(self, request):
        user = request.user

        # Validate everything before writing anything, so a rejected GST number
        # cannot leave the user's name half-updated.
        user_serializer = UserSerializer(user, data=request.data, partial=True)
        user_serializer.is_valid(raise_exception=True)

        profile_data = request.data.get('profile', {})
        profile, _ = UserProfile.objects.get_or_create(user=user)
        profile_serializer = None
        if profile_data:
            profile_serializer = UserProfileSerializer(
                profile, data=profile_data, partial=True
            )
            if not profile_serializer.is_valid():
                # Nest under `profile` so the client sees the same shape it sent.
                raise serializers.ValidationError(
                    {'profile': profile_serializer.errors}
                )

        # Only the fields a customer may change; is_staff/id stay read-only.
        for field in ['first_name', 'last_name', 'email']:
            if field in user_serializer.validated_data:
                setattr(user, field, user_serializer.validated_data[field])
        # Save the user BEFORE the profile: the post_save signal re-saves
        # `user.profile`, which would otherwise write the pre-update copy back.
        user.save()

        if profile_serializer is not None:
            profile_serializer.save()
            # `user.profile` may still point at the instance the post_save
            # signal loaded, which predates this write. Point it at the saved
            # object so the response reflects what was just stored.
            user.profile = profile

        return Response(UserSerializer(user).data)


# Password Reset - Request
class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = request.data.get('email', '').strip()
        if not email:
            return Response({'error': 'Email is required'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            # Don't reveal whether email exists
            return Response({'message': 'If this email exists, a reset link has been sent.'})

        token = default_token_generator.make_token(user)
        uid = urlsafe_base64_encode(force_bytes(user.pk))

        reset_url = f"https://ananta-mart.in/reset-password?uid={uid}&token={token}"

        try:
            send_mail(
                subject='Anantamart - Password Reset',
                message=f'Click the link to reset your password: {reset_url}',
                from_email=settings.DEFAULT_FROM_EMAIL if hasattr(settings, 'DEFAULT_FROM_EMAIL') else 'noreply@ananta-mart.in',
                recipient_list=[email],
                fail_silently=False,
            )
        except Exception as e:
            return Response({'error': 'Failed to send email. Please try again later.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        return Response({'message': 'If this email exists, a reset link has been sent.'})


# Password Reset - Confirm
class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        uid = request.data.get('uid', '')
        token = request.data.get('token', '')
        new_password = request.data.get('new_password', '')

        if not uid or not token or not new_password:
            return Response({'error': 'uid, token, and new_password are required'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            user_id = force_str(urlsafe_base64_decode(uid))
            user = User.objects.get(pk=user_id)
        except (TypeError, ValueError, User.DoesNotExist):
            return Response({'error': 'Invalid reset link'}, status=status.HTTP_400_BAD_REQUEST)

        if not default_token_generator.check_token(user, token):
            return Response({'error': 'Reset link has expired'}, status=status.HTTP_400_BAD_REQUEST)

        # Same policy as registration — a reset must not be a way to set a
        # weaker password than signup would allow.
        try:
            validate_password(new_password, user=user)
        except DjangoValidationError as exc:
            return Response({'error': list(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)

        user.set_password(new_password)
        user.save()
        return Response({'message': 'Password has been reset successfully'})


# Google Sign-In
class GoogleLoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        token = request.data.get('credential')
        if not token:
            return Response({'error': 'Google credential is required'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            # Verify the Google ID token
            idinfo = id_token.verify_oauth2_token(
                token,
                google_requests.Request(),
                settings.GOOGLE_CLIENT_ID
            )

            email = idinfo.get('email')
            first_name = idinfo.get('given_name', '')
            last_name = idinfo.get('family_name', '')

            if not email:
                return Response({'error': 'Email not found in Google account'}, status=status.HTTP_400_BAD_REQUEST)

            # Find existing user by email, or create new one
            user = User.objects.filter(email=email).first()
            created = False

            if not user:
                user = User.objects.create_user(
                    username=email.split('@')[0],
                    email=email,
                    first_name=first_name,
                    last_name=last_name,
                )
                created = True
            else:
                # Update name if blank
                if not user.first_name:
                    user.first_name = first_name
                if not user.last_name:
                    user.last_name = last_name
                user.save()

            # Ensure profile exists
            UserProfile.objects.get_or_create(user=user)

            # Generate JWT tokens
            refresh = RefreshToken.for_user(user)

            response = Response({
                'access': str(refresh.access_token),
                # Same shape as /user/me/ so the client can trust this object.
                # A hand-built dict here previously omitted is_staff, which made
                # the admin route guard treat staff users as non-staff.
                'user': UserSerializer(user).data,
                'created': created,
            })
            return set_refresh_cookie(response, refresh)

        except ValueError as e:
            return Response({'error': f'Invalid Google token: {str(e)}'}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)