"""The refresh token must live in an HttpOnly cookie, not in the response body.

A token in localStorage is readable by any script on the page, so an XSS bug
becomes full account takeover. The access token stays in the body (short-lived,
held in memory by the client); the refresh token is only ever a cookie.
"""
import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient

LOGIN_URL = '/api/user/login/'
REFRESH_URL = '/api/user/token/refresh/'
LOGOUT_URL = '/api/user/logout/'
COOKIE = 'refresh_token'


@pytest.fixture
def user(db):
    return User.objects.create_user(
        username='cookieuser',
        email='cookie@anantamart.test',
        password='Str0ng-Passphrase-42',
    )


@pytest.mark.django_db
def test_login_returns_access_in_body_and_refresh_in_cookie(user):
    response = APIClient().post(
        LOGIN_URL, {'username': 'cookieuser', 'password': 'Str0ng-Passphrase-42'},
        format='json',
    )

    assert response.status_code == 200
    assert response.data['access']
    assert 'refresh' not in response.data

    cookie = response.cookies[COOKIE]
    assert cookie.value
    assert cookie['httponly'] is True
    assert cookie['path'] == '/api/'


@pytest.mark.django_db
def test_refresh_reads_the_cookie_and_issues_a_new_access_token(user):
    client = APIClient()
    login = client.post(
        LOGIN_URL, {'username': 'cookieuser', 'password': 'Str0ng-Passphrase-42'},
        format='json',
    )
    refresh_value = login.cookies[COOKIE].value

    # No body payload: the cookie is the only source.
    client.cookies[COOKIE] = refresh_value
    response = client.post(REFRESH_URL, {}, format='json')

    assert response.status_code == 200
    assert response.data['access']


@pytest.mark.django_db
def test_refresh_without_a_cookie_is_rejected(user):
    response = APIClient().post(REFRESH_URL, {}, format='json')

    assert response.status_code == 401


@pytest.mark.django_db
def test_refresh_with_a_bogus_cookie_is_rejected_and_cleared(user):
    client = APIClient()
    client.cookies[COOKIE] = 'not-a-token'

    response = client.post(REFRESH_URL, {}, format='json')

    assert response.status_code == 401
    # The bad cookie is deleted so the browser stops sending it.
    assert response.cookies[COOKIE].value == ''


@pytest.mark.django_db
def test_logout_clears_the_refresh_cookie(user):
    client = APIClient()
    login = client.post(
        LOGIN_URL, {'username': 'cookieuser', 'password': 'Str0ng-Passphrase-42'},
        format='json',
    )
    client.cookies[COOKIE] = login.cookies[COOKIE].value

    response = client.post(LOGOUT_URL, {}, format='json')

    assert response.status_code == 200
    assert response.cookies[COOKIE].value == ''
