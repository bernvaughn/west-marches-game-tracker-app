"""Tests for the club rules edition setting (U369)."""

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse

from accounts.models import Club
from character_options.models import Feat, Species
from starting_equipment.models import StartingEquipmentTemplate

pytestmark = [pytest.mark.django_db, pytest.mark.story("U369")]


def _url(club):
    return reverse("accounts:club_settings", args=[club.slug])


def test_default_is_2024(club):
    assert club.rules_edition == "2024"


def test_admin_switches_and_back(club, club_admin, login):
    c = login(club_admin)
    r = c.post(_url(club), {"form": "rules_edition", "rules_edition": "2014"})
    assert r.status_code == 302
    club.refresh_from_db()
    assert club.rules_edition == "2014"
    assert any("2014" in m.message for m in get_messages(r.wsgi_request))
    c.post(_url(club), {"form": "rules_edition", "rules_edition": "2024"})
    club.refresh_from_db()
    assert club.rules_edition == "2024"


def test_player_and_gm_get_403(club, player, game_master, login):
    for user in (player, game_master):
        r = login(user).post(_url(club), {"form": "rules_edition", "rules_edition": "2014"})
        assert r.status_code == 403
    club.refresh_from_db()
    assert club.rules_edition == "2024"


def test_invalid_value_rerenders(club, club_admin, login):
    r = login(club_admin).post(_url(club), {"form": "rules_edition", "rules_edition": "1999"})
    assert r.status_code == 200
    club.refresh_from_db()
    assert club.rules_edition == "2024"


def test_switch_writes_only_rules_edition(club, club_admin, login):
    species = Species.objects.create(club=club, name="Quiet", is_active=False)
    feat = Feat.objects.create(club=club, name="Loud", is_active=True)
    on = StartingEquipmentTemplate.objects.create(club=club, name="On", is_active=True)
    off = StartingEquipmentTemplate.objects.create(club=club, name="Off", is_active=False)
    before = Club.objects.values().get(pk=club.pk)
    c = login(club_admin)
    c.post(_url(club), {"form": "rules_edition", "rules_edition": "2014"})
    c.post(_url(club), {"form": "rules_edition", "rules_edition": "2024"})
    after = Club.objects.values().get(pk=club.pk)
    assert after.pop("settings_saved_at") is not None
    before.pop("settings_saved_at")
    assert after == before
    for obj, expected in ((species, False), (feat, True), (on, True), (off, False)):
        obj.refresh_from_db()
        assert obj.is_active is expected


def test_settings_page_explains_and_links(club, club_admin, login):
    r = login(club_admin).get(_url(club))
    body = r.content.decode()
    assert "Rules edition" in body
    assert "Existing characters keep the edition they were made under" in body
    assert reverse("starting_equipment:templates", args=[club.slug]) in body


def test_options_pages_name_the_edition(club, club_admin, login):
    c = login(club_admin)
    for url in (
        reverse("character_options:list", args=[club.slug, "species"]),
        reverse("character_options:feat_list", args=[club.slug]),
    ):
        body = c.get(url).content.decode()
        assert "2024 rules" in body
        assert _url(club) in body
    club.rules_edition = "2014"
    club.save(update_fields=["rules_edition"])
    body = c.get(reverse("character_options:feat_list", args=[club.slug])).content.decode()
    assert "2014 rules" in body
