import pytest
from django.test import Client
from django.contrib.auth import login as django_login
from accounts.models import User


@pytest.fixture
def client_with_session_cookie(login):
    """
    Fixture that returns a Django test client with a real session cookie.
    
    This fixture uses the existing ``login`` fixture to create a client,
    then forces login to ensure a proper session is created.
    """
    def _client_with_session(user):
        client = Client()
        # Use Django's login method to ensure proper session handling
        django_login(user)
        return client
    
    return _client_with_session