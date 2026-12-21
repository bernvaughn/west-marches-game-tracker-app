from importlib import import_module

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model

from tests.browser import session_cookie


@pytest.mark.django_db
@pytest.mark.story("U612")
def test_session_cookie_belongs_to_the_user():
    user = get_user_model().objects.create_user(email="cookie@example.com", password="x")
    value = session_cookie(user)
    assert value
    store = import_module(settings.SESSION_ENGINE).SessionStore(session_key=value)
    assert store["_auth_user_id"] == str(user.pk)
