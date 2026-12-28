"""Tests for the member spell pages."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from character_options.models import CharacterClass
from spells.models import Spell
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db, pytest.mark.story("U874")]


def list_url(club):
    return reverse("spells:list", args=[club.slug])


def detail_url(spell):
    return reverse("spells:detail", args=[spell.club.slug, spell.pk])


@pytest.fixture
def spell(club):
    return Spell.objects.create(club=club, name="Zap", level=1)


@pytest.mark.parametrize("who", ["player", "game_master"])
def test_members_read_list_and_detail(who, club, spell, login, request):
    c = login(request.getfixturevalue(who))
    resp = c.get(list_url(club))
    assert resp.status_code == 200
    assert "Zap" in resp.content.decode()
    assert c.get(detail_url(spell)).status_code == 200


def test_anonymous_is_sent_to_login(client, club, spell):
    assert client.get(list_url(club)).status_code == 302
    assert client.get(detail_url(spell)).status_code == 302


def test_other_club_member_is_refused_and_spell_is_scoped(
    club, other_club, spell, login, django_user_model
):
    outsider = django_user_model.objects.create_user(email="out@example.com", password="x")
    Membership.objects.create(user=outsider, club=other_club)
    c = login(outsider)
    assert c.get(list_url(club)).status_code in (403, 404)
    assert c.get(detail_url(spell)).status_code in (403, 404)


def test_spell_of_another_club_is_not_listed_or_opened(club, other_club, player, login):
    foreign = Spell.objects.create(club=other_club, name="Foreign", level=2)
    c = login(player)
    assert "Foreign" not in c.get(list_url(club)).content.decode()
    assert c.get(reverse("spells:detail", args=[club.slug, foreign.pk])).status_code == 404


@pytest.mark.parametrize("who", ["player", "game_master"])
def test_turned_off_spell_is_hidden_from_members(who, club, login, request):
    off = Spell.objects.create(club=club, name="Hidden", level=1, is_active=False)
    c = login(request.getfixturevalue(who))
    assert "Hidden" not in c.get(list_url(club)).content.decode()
    assert c.get(detail_url(off)).status_code == 404


def test_club_admin_sees_turned_off_spell_and_manage_links(club, club_admin, login):
    off = Spell.objects.create(club=club, name="Hidden", level=1, is_active=False)
    c = login(club_admin)
    body = c.get(list_url(club)).content.decode()
    assert "Hidden" in body and "Off" in body
    assert reverse("spell_admin:list", args=[club.slug]) in body
    detail = c.get(detail_url(off))
    assert detail.status_code == 200
    assert reverse("spell_admin:edit", args=[club.slug, off.pk]) in detail.content.decode()


def test_filters_narrow_the_list(club, player, login):
    wizard = CharacterClass.objects.create(club=club, name="Wizard")
    a = Spell.objects.create(club=club, name="Alpha", level=1)
    a.classes.add(wizard)
    Spell.objects.create(club=club, name="Beta", level=3)
    c = login(player)
    body = strip_tokens(c.get(list_url(club), {"level": "3"}).content.decode())
    assert "Beta" in body and "Alpha" not in body
    body = strip_tokens(c.get(list_url(club), {"class": str(wizard.pk)}).content.decode())
    assert "Alpha" in body and "Beta" not in body


@pytest.mark.parametrize("who", ["player", "game_master"])
def test_members_see_no_admin_urls_and_admin_urls_refuse(who, club, spell, login, request):
    c = login(request.getfixturevalue(who))
    admin_prefix = f"/c/{club.slug}/options/spells/"
    for url in (list_url(club), detail_url(spell)):
        assert admin_prefix not in c.get(url).content.decode()
    assert c.get(reverse("spell_admin:list", args=[club.slug])).status_code == 403
    assert c.get(reverse("spell_admin:detail", args=[club.slug, spell.pk])).status_code == 403


def test_menu_links_to_spells_for_a_player(club, player, login):
    body = login(player).get(reverse("club_home", args=[club.slug]), follow=True).content.decode()
    assert f'href="{list_url(club)}"' in body


def text_url(spell):
    return reverse("spells:text", args=[spell.club.slug, spell.pk])


@pytest.mark.story("U1558")
def test_text_fragment_shows_description_and_scaling(club, player, login):
    sp = Spell.objects.create(
        club=club,
        name="Zap",
        level=0,
        description="A bolt of blue light.",
        scaling_by="character_level",
        scaling_text="The bolt grows at level 5.",
    )
    body = login(player).get(text_url(sp)).content.decode()
    assert "A bolt of blue light." in body
    assert "Scaling" in body
    assert "The bolt grows at level 5." in body


@pytest.mark.story("U1558")
def test_text_fragment_without_description_says_so(spell, player, login):
    body = login(player).get(text_url(spell)).content.decode()
    assert "This spell has no description." in body


@pytest.mark.story("U1558")
def test_text_fragment_scope(club, other_club, club_admin, player, login, client):
    off = Spell.objects.create(club=club, name="Hidden", level=1, is_active=False)
    foreign = Spell.objects.create(club=other_club, name="Foreign", level=1)
    assert login(player).get(text_url(off)).status_code == 404
    assert login(player).get(text_url(foreign)).status_code == 404
    assert login(club_admin).get(text_url(off)).status_code == 200
    client.logout()
    assert client.get(text_url(off)).status_code == 302
