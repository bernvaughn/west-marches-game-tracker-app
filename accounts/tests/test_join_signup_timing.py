"""Check password work through the invite sign-up page."""

from unittest.mock import patch

import pytest
from django.contrib.auth.hashers import get_hasher
from django.core.cache import cache
from django.urls import reverse

from accounts import invites
from accounts.forms.join import JoinSignUpForm
from accounts.models import User


@pytest.mark.django_db
@pytest.mark.story("U2385")
@pytest.mark.parametrize("case", ["new", "taken", "race"])
def test_join_signup_hashes_twice(client, club, club_admin, monkeypatch, case):
    cache.clear()
    link = invites.create_link(club, created_by=club_admin)
    email = "player@example.com"
    if case != "new":
        User.objects.create_user(email, password="original")
    if case == "race":
        # Simulate a competing sign-up after validation. Let the real insert fail.
        monkeypatch.setattr(JoinSignUpForm, "clean_email", lambda self: email)

    hasher = get_hasher()
    with patch.object(hasher, "encode", wraps=hasher.encode) as encode:
        response = client.post(
            reverse("join_new_account", args=[link.token]),
            {
                "email": email,
                "display_name": "Newbie",
                "password1": "Abcd1234!",
                "password2": "Abcd1234!",
            },
        )

    assert response.status_code == 302
    assert response.url == reverse("join_check_email", args=[link.token])
    assert encode.call_count == 2
