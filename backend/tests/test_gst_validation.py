"""Profile updates must validate the GST number.

`ProfileView.put` used to write fields with `setattr` + `save()`, which skips
model `clean()`. Any text was therefore stored and would satisfy the
`HasGSTNumber` B2B gate.
"""
import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient

from apps.users.models import UserProfile, is_valid_gst_number

PROFILE_URL = '/api/user/me/'
VALID_GST = '22AAAAA0000A1Z5'


@pytest.fixture
def client_and_user(db):
    user = User.objects.create_user(
        username='b2b', email='b2b@anantamart.test', password='test-pass-123'
    )
    UserProfile.objects.get_or_create(user=user)
    client = APIClient()
    client.force_authenticate(user=user)
    return client, user


@pytest.mark.django_db
def test_invalid_gst_number_is_rejected(client_and_user):
    client, user = client_and_user

    response = client.put(
        PROFILE_URL, {'profile': {'gst_number': 'not-a-gst'}}, format='json'
    )

    assert response.status_code == 400
    assert 'gst_number' in response.data['profile']
    user.profile.refresh_from_db()
    assert user.profile.gst_number == ''


@pytest.mark.django_db
def test_valid_gst_number_is_accepted(client_and_user):
    client, user = client_and_user

    response = client.put(
        PROFILE_URL, {'profile': {'gst_number': VALID_GST}}, format='json'
    )

    assert response.status_code == 200
    # The response must reflect the write, not the pre-update profile.
    assert response.data['profile']['gst_number'] == VALID_GST
    user.profile.refresh_from_db()
    assert user.profile.gst_number == VALID_GST


@pytest.mark.django_db
def test_gst_number_is_normalised_to_uppercase(client_and_user):
    client, user = client_and_user

    response = client.put(
        PROFILE_URL, {'profile': {'gst_number': VALID_GST.lower()}}, format='json'
    )

    assert response.status_code == 200
    user.profile.refresh_from_db()
    assert user.profile.gst_number == VALID_GST


@pytest.mark.django_db
def test_blank_gst_number_clears_the_field(client_and_user):
    client, user = client_and_user
    user.profile.gst_number = VALID_GST
    user.profile.save()

    response = client.put(PROFILE_URL, {'profile': {'gst_number': ''}}, format='json')

    assert response.status_code == 200
    user.profile.refresh_from_db()
    assert user.profile.gst_number == ''


@pytest.mark.django_db
def test_rejected_gst_does_not_partially_update_the_user(client_and_user):
    """Validation runs before any write, so a bad GST cannot half-apply a PUT."""
    client, user = client_and_user

    response = client.put(
        PROFILE_URL,
        {'first_name': 'Changed', 'profile': {'gst_number': 'bogus'}},
        format='json',
    )

    assert response.status_code == 400
    user.refresh_from_db()
    assert user.first_name == ''


@pytest.mark.django_db
def test_has_gst_number_permission_rejects_a_malformed_stored_value(client_and_user):
    """Rows written before validation existed must not pass the B2B gate."""
    from core.permissions import HasGSTNumber

    _, user = client_and_user
    user.profile.gst_number = 'anything'
    user.profile.save()

    request = type('Request', (), {'user': user, 'method': 'GET'})()
    assert HasGSTNumber().has_permission(request, None) is False

    user.profile.gst_number = VALID_GST
    user.profile.save()
    assert HasGSTNumber().has_permission(request, None) is True


def test_is_valid_gst_number_accepts_and_rejects():
    assert is_valid_gst_number(VALID_GST) is True
    assert is_valid_gst_number(VALID_GST.lower()) is True
    assert is_valid_gst_number('') is False
    assert is_valid_gst_number('22AAAAA0000A1Z') is False
    assert is_valid_gst_number('22AAAAA0000A1Z55') is False
    assert is_valid_gst_number('<script>') is False
