"""Tests of the spell swap page."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from spells.models import CharacterSpell, SpellSwapOffer
from spells.tests.test_swap_service import gm, owner, setup  # noqa: F401

pytestmark = pytest.mark.django_db


def url(club, hero, offer):
    return reverse("spells:swap", args=[club.slug, hero.pk, offer.pk])


@pytest.mark.story("U883")
def test_get_shows_the_form(club, player, login, setup):  # noqa: F811
    hero, offer, *_rest = setup
    response = login(player).get(url(club, hero, offer))
    body = response.content.decode()
    assert response.status_code == 200
    assert "Cantrip: Fire Bolt" in body and "Level 1: Shield" in body
    assert "Cantrip: Spark" in body and "Level 1: Bless" in body
    assert "Skip this swap" in body


@pytest.mark.story("U883")
def test_post_swaps_then_a_second_is_refused(club, player, login, setup):  # noqa: F811
    hero, offer, old_cantrip, _s, spark, _b, _c = setup
    client = login(player)
    data = {"action": "swap", "old": old_cantrip.pk, "new": spark.pk}
    response = client.post(url(club, hero, offer), data)
    assert response.status_code == 302
    assert response.url == reverse("spells:choose", args=[club.slug, hero.pk])
    assert CharacterSpell.objects.filter(character=hero, spell=spark).exists()
    again = client.post(url(club, hero, offer), data)
    assert again.status_code == 400
    assert "already used the swap" in again.content.decode()
    assert "used the swap" in client.get(url(club, hero, offer)).content.decode()


@pytest.mark.story("U883")
def test_bad_post_is_400(club, player, login, setup):  # noqa: F811
    hero, offer, old_cantrip, _s, _spark, bless, _c = setup
    response = login(player).post(
        url(club, hero, offer), {"action": "swap", "old": old_cantrip.pk, "new": bless.pk}
    )
    assert response.status_code == 400
    assert SpellSwapOffer.objects.get(pk=offer.pk).state == "open"


@pytest.mark.story("U883")
def test_skip(club, player, login, setup):  # noqa: F811
    hero, offer, *_rest = setup
    response = login(player).post(url(club, hero, offer), {"action": "skip"})
    assert response.status_code == 302
    assert SpellSwapOffer.objects.get(pk=offer.pk).state == "skipped"
    assert "skipped" in login(player).get(url(club, hero, offer)).content.decode()


@pytest.mark.story("U883")
def test_other_member_is_refused(club, other_player, login, setup):  # noqa: F811
    hero, offer, *_rest = setup
    assert login(other_player).get(url(club, hero, offer)).status_code in (403, 404)
    response = login(other_player).post(url(club, hero, offer), {"action": "skip"})
    assert response.status_code in (403, 404)
    assert SpellSwapOffer.objects.get(pk=offer.pk).state == "open"


@pytest.mark.story("U883")
def test_other_club_gets_404(club, other_club, login, setup):  # noqa: F811
    from django.contrib.auth import get_user_model

    hero, offer, *_rest = setup
    user = get_user_model().objects.create_user(email="x@example.com", password="x")
    Membership.objects.create(user=user, club=other_club)
    client = login(user)
    other_url = reverse("spells:swap", args=[other_club.slug, hero.pk, offer.pk])
    assert client.get(other_url).status_code == 404


@pytest.mark.story("U883")
def test_offer_of_another_character_is_404(club, owner, player, login, setup):  # noqa: F811
    from player_characters.models import Character

    hero, offer, *_rest = setup
    other = Character.objects.create(club=club, owner=owner, name="Two")
    assert login(player).get(url(club, other, offer)).status_code == 404
