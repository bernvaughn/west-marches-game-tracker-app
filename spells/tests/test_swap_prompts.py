"""Tests of the prompts that lead to a spell swap offer."""

import pytest
from django.urls import reverse

from accounts.tests.test_dashboard_ready import _ready_result
from spells.models import SpellSwapOffer
from spells.tests.test_swap_service import gm, owner, setup  # noqa: F401

pytestmark = [pytest.mark.django_db, pytest.mark.story("U883")]


def _rows(club, player, hero):
    return {r["key"]: r for r in _ready_result(club, player, hero)["top_rows"]}


def _sheet(client, club, hero):
    return client.get(reverse("characters:detail", args=[club.slug, hero.pk])).content.decode()


def _choose(client, club, hero):
    return client.get(reverse("spells:choose", args=[club.slug, hero.pk])).content.decode()


def test_prompts_show_for_the_owner(club, player, login, setup):  # noqa: F811
    hero, offer, *_rest = setup
    row = _rows(club, player, hero)["spell_swap"]
    swap_url = reverse("spells:swap", args=[club.slug, hero.pk, offer.pk])
    assert row["label"] == "Swap a spell" and row["url"] == swap_url
    assert row["detail"].endswith("level 4")
    client = login(player)
    sheet = _sheet(client, club, hero)
    assert swap_url in sheet
    assert swap_url in _choose(client, club, hero)


def test_prompts_go_after_a_skip(club, player, login, setup):  # noqa: F811
    hero, offer, *_rest = setup
    client = login(player)
    client.post(reverse("spells:swap", args=[club.slug, hero.pk, offer.pk]), {"action": "skip"})
    assert SpellSwapOffer.objects.get(pk=offer.pk).state == "skipped"
    assert "spell_swap" not in _rows(club, player, hero)
    assert "/swaps/" not in _sheet(client, club, hero)
    assert "Swap a spell" not in _choose(client, club, hero)


def test_prompts_go_after_a_swap(club, player, login, setup):  # noqa: F811
    hero, offer, old_cantrip, _s, spark, *_rest = setup
    client = login(player)
    client.post(
        reverse("spells:swap", args=[club.slug, hero.pk, offer.pk]),
        {"action": "swap", "old": old_cantrip.pk, "new": spark.pk},
    )
    assert "spell_swap" not in _rows(club, player, hero)
    assert "/swaps/" not in _sheet(client, club, hero)


def test_other_member_sees_nothing(club, other_player, login, setup):  # noqa: F811
    hero, offer, *_rest = setup
    client = login(other_player)
    swap_url = reverse("spells:swap", args=[club.slug, hero.pk, offer.pk])
    assert swap_url not in _sheet(client, club, hero)
    assert swap_url not in _choose(client, club, hero)
