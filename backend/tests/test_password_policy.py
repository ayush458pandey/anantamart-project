"""Password policy must be enforced on every path that sets a password.

Before this, `RegisterSerializer` only required 8 characters (so `12345678`
passed), `PasswordResetConfirmView` had its own `len < 8` check, and a second
registration serializer in `core` had no minimum at all.
"""
import pytest
from django.contrib.auth.models import User
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient

REGISTER_URL = '/api/user/register/'
RESET_CONFIRM_URL = '/api/user/password-reset-confirm/'


def _register_payload(password, username='newuser', email='new@anantamart.test'):
    return {
        'username': username,
        'email': email,
        'password': password,
        'password2': password,
        'first_name': 'New',
        'last_name': 'User',
    }


@pytest.mark.django_db
@pytest.mark.parametrize('password', ['12345678', 'password', 'abcdefgh'])
def test_weak_passwords_are_rejected_at_registration(password):
    response = APIClient().post(
        REGISTER_URL, _register_payload(password), format='json'
    )

    assert response.status_code == 400
    assert 'password' in response.data
    assert not User.objects.filter(username='newuser').exists()


@pytest.mark.django_db
def test_strong_password_is_accepted_at_registration():
    response = APIClient().post(
        REGISTER_URL, _register_payload('Str0ng-Passphrase-42'), format='json'
    )

    assert response.status_code == 201
    assert User.objects.filter(username='newuser').exists()


@pytest.mark.django_db
def test_password_similar_to_username_is_rejected():
    response = APIClient().post(
        REGISTER_URL,
        _register_payload('newuser@anantamart.test', username='newuser'),
        format='json',
    )

    assert response.status_code == 400
    assert 'password' in response.data


@pytest.mark.django_db
def test_weak_password_is_rejected_on_reset():
    user = User.objects.create_user(
        username='resetme', email='reset@anantamart.test', password='Str0ng-Passphrase-42'
    )
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)

    response = APIClient().post(
        RESET_CONFIRM_URL,
        {'uid': uid, 'token': token, 'new_password': '12345678'},
        format='json',
    )

    assert response.status_code == 400
    user.refresh_from_db()
    assert user.check_password('Str0ng-Passphrase-42')


@pytest.mark.django_db
def test_strong_password_is_accepted_on_reset():
    user = User.objects.create_user(
        username='resetme', email='reset@anantamart.test', password='Str0ng-Passphrase-42'
    )
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)

    response = APIClient().post(
        RESET_CONFIRM_URL,
        {'uid': uid, 'token': token, 'new_password': 'An0ther-Str0ng-Pass'},
        format='json',
    )

    assert response.status_code == 200
    user.refresh_from_db()
    assert user.check_password('An0ther-Str0ng-Pass')


@pytest.mark.django_db
def test_the_unvalidated_core_registration_endpoint_is_gone():
    """`core` had a second serializer with no password minimum at all."""
    response = APIClient().post(
        '/api/v1/user/register/', _register_payload('12345678'), format='json'
    )

    # The route no longer exists in core; the users-app route (which validates)
    # is the only one left, and it rejects the weak password.
    assert response.status_code in (400, 404)
    assert not User.objects.filter(username='newuser').exists()
