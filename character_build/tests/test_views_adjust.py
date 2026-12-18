"""Tests for the Adjust modal view."""

import pytest
from django.urls import reverse

from character_build.models import NumberAdjustment, NumberAdjustmentChange

ADJUST = "U628"
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def url(club, character):
    return reverse("character_build:number_adjust", args=[club.slug, character.pk, "ac"])


@pytest.fixture
def sheet(club, character):
    return reverse("characters:detail", args=[club.slug, character.pk])


@pytest.mark.django_db
@pytest.mark.story(ADJUST)
def test_modal_set_and_clear(url, sheet, player, login):
    client = login(player)
    response = client.get(url, **HX)
    assert response.status_code == 200
    assert "Adjust" in response.content.decode()
    response = client.post(url, {"amount": "2", "note": "Ring"}, **HX)
    assert response.status_code == 204
    assert response["HX-Redirect"] == sheet
    assert NumberAdjustment.objects.get().amount == 2
    body = client.get(url, **HX).content.decode()
    assert "Ring" in body and "Last changes" in body
    response = client.post(url, {"action": "clear"}, **HX)
    assert response["HX-Redirect"] == sheet
    assert not NumberAdjustment.objects.exists()
    assert NumberAdjustmentChange.objects.count() == 2


@pytest.mark.django_db
@pytest.mark.story(ADJUST)
def test_keyed_number(club, character, game_master, login):
    url = reverse(
        "character_build:number_adjust_key", args=[club.slug, character.pk, "ability", "strength"]
    )
    response = login(game_master).post(url, {"amount": "-1", "note": "Curse"}, **HX)
    assert response.status_code == 204
    assert NumberAdjustment.objects.get().key == "strength"


@pytest.mark.django_db
@pytest.mark.story(ADJUST)
def test_refusals_and_errors(club, character, url, sheet, player, other_player, login):
    assert login(other_player).get(url, **HX).status_code == 403
    assert login(other_player).post(url, {"amount": "1", "note": "x"}, **HX).status_code == 403
    client = login(player)
    bad = reverse("character_build:number_adjust", args=[club.slug, character.pk, "nope"])
    assert client.get(bad, **HX).status_code == 404
    bad_key = reverse(
        "character_build:number_adjust_key", args=[club.slug, character.pk, "ability", "luck"]
    )
    assert client.get(bad_key, **HX).status_code == 404
    assert client.post(url, {"amount": "0", "note": "x"}, **HX).status_code == 400
    assert client.get(url).status_code == 302
    assert not NumberAdjustment.objects.exists()
