"""The what's-new day setting and the digest preference (U1011)."""

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from accounts.models import Membership
from mail.models import ClubMailSettings, EmailPreference, NoticeSent
from mail.preferences import unsubscribe_link, wants

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1011")]


def _url(club):
    return reverse("mail:reminder_settings", args=[club.slug])


def _settings(club):
    return ClubMailSettings.objects.get_or_create(club=club)[0]


def test_default_is_off_and_range_is_validated(club):
    obj = _settings(club)
    assert obj.whats_new_days is None
    for ok in (1, 21):
        obj.whats_new_days = ok
        obj.full_clean()
    for bad in (0, 22):
        obj.whats_new_days = bad
        with pytest.raises(ValidationError):
            obj.full_clean()


def test_post_saves_and_clears(club, club_admin, login):
    c = login(club_admin)
    assert c.post(_url(club), {"reminder_days": ["3"], "whats_new_days": "7"}).status_code == 302
    assert _settings(club).whats_new_days == 7
    assert b'value="7"' in c.get(_url(club)).content
    c.post(_url(club), {"reminder_days": ["3"], "whats_new_days": ""})
    assert _settings(club).whats_new_days is None


@pytest.mark.parametrize("bad", ["0", "22", "abc", "-1", "2.5"])
def test_invalid_value_saves_nothing(club, club_admin, login, bad):
    obj = _settings(club)
    obj.whats_new_days = 5
    obj.save()
    response = login(club_admin).post(_url(club), {"reminder_days": ["1"], "whats_new_days": bad})
    assert response.status_code == 200
    assert b"from 1 to 21" in response.content
    obj.refresh_from_db()
    assert obj.whats_new_days == 5
    assert obj.reminder_days == [3]


def _membership(user, club):
    return Membership.objects.get(user=user, club=club)


def test_preferences_toggle(club, player, login):
    _settings(club)
    c = login(player)
    url = reverse("mail:preferences", args=[club.slug])
    assert "What&#x27;s new emails" in c.get(url).content.decode() or (
        "What's new emails" in c.get(url).content.decode()
    )
    membership = _membership(player, club)
    assert wants(membership, "digest") is True
    c.post(url, {"kind": "digest"})
    assert EmailPreference.objects.get(membership=membership, kind="digest").enabled is False
    assert wants(membership, "digest") is False


def test_unsubscribe_digest_link(club, player, client):
    membership = _membership(player, club)
    url = unsubscribe_link(player, club, "digest")
    token = url.split("/mail/unsubscribe/")[1].rstrip("/")
    target = reverse("mail_public:unsubscribe", kwargs={"token": token})
    assert "what's-new emails" in client.get(target).content.decode().replace("&#x27;", "'")
    client.post(target)
    assert EmailPreference.objects.get(membership=membership, kind="digest").enabled is False


def test_notice_sent_accepts_digest(player):
    NoticeSent(kind="digest", key="s1", user=player).full_clean(exclude=["created"])
