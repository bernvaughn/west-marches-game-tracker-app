import pytest
from django.contrib.auth import authenticate
from django.test import Client
from django.urls import reverse

from accounts.models import User
from accounts.passwords import check_password_rules, password_rules

# (password, passes) for a member: 7, 8, and 12 with no upper-case letter.
MEMBER_CASES = [("Zq7!mkw", False), ("Zq7!mkwp", True), ("zq7!mkwpxytv", False)]
# For a site admin: 8 and 11 are too short, 12 passes, 12 with no upper-case fails.
ADMIN_CASES = [
    ("Zq7!mkwp", False),
    ("Zq7!mkwpxyt", False),
    ("Zq7!mkwpxytv", True),
    ("zq7!mkwpxytv", False),
]


@pytest.mark.story("U2461")
@pytest.mark.parametrize(("password", "ok"), MEMBER_CASES)
def test_member_rules(player, password, ok):
    assert check_password_rules(password, player)[2] is (not ok)


@pytest.mark.story("U2461")
@pytest.mark.parametrize(("password", "ok"), ADMIN_CASES)
def test_site_admin_rules(site_admin, password, ok):
    assert check_password_rules(password, site_admin)[2] is (not ok)


@pytest.mark.story("U2461")
def test_checklist_shows_length_for_the_person(player, site_admin):
    def length_rule(user):
        rules = password_rules(user=user)[0]
        return next(r["text"] for r in rules if r["code"] == "password_too_short")

    assert length_rule(player) == "At least 8 characters."
    assert length_rule(site_admin) == "At least 12 characters."
    assert length_rule(None) == "At least 8 characters."


def _change(client, new):
    return client.post(
        reverse("password_change"),
        {"old_password": "pw", "new_password1": new, "new_password2": new},
    )


@pytest.mark.story("U2461")
def test_change_page_refuses_short_password_for_site_admin(site_admin):
    client = Client()
    assert client.login(email=site_admin.email, password="pw")
    page = client.get(reverse("password_change"))
    assert "At least 12 characters." in page.content.decode()
    assert _change(client, "Zq7!mkwp").status_code == 200
    assert authenticate(email=site_admin.email, password="Zq7!mkwp") is None
    assert _change(client, "Zq7!mkwpxytv").status_code == 302


@pytest.mark.story("U2461")
def test_change_page_keeps_eight_for_member(player):
    client = Client()
    assert client.login(email=player.email, password="pw")
    assert _change(client, "Zq7!mkwp").status_code == 302


@pytest.mark.story("U2461")
def test_site_admin_with_short_password_still_signs_in(db):
    User.objects.create_superuser("root@example.com", password="Old-1!ab")
    assert authenticate(email="root@example.com", password="Old-1!ab") is not None
    client = Client()
    assert client.login(email="root@example.com", password="Old-1!ab")
    assert client.get("/").status_code == 200
