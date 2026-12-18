import pytest
from django.db import IntegrityError, transaction
from django.urls import reverse

from character_ac.models import AcChange, CharacterAc, WornItem
from character_ac.tests.factories import make_armor, make_shield, mark, set_method
from core import club_export

pytestmark = [pytest.mark.django_db, pytest.mark.story("U713")]


def test_one_armor_and_one_shield(club, character):
    mark(character, make_armor(club, "Leather", 11, "full"), "armor")
    with pytest.raises(IntegrityError), transaction.atomic():
        mark(character, make_armor(club, "Plate", 18, "none"), "armor")
    mark(character, make_shield(club), "shield")
    with pytest.raises(IntegrityError), transaction.atomic():
        mark(character, make_shield(club, "Buckler", 1), "shield")


def test_many_bonuses_but_one_mark_per_item(club, character):
    ring = make_shield(club, "Ring", 1)
    mark(character, ring, "bonus")
    mark(character, make_shield(club, "Cloak", 1), "bonus")
    with pytest.raises(IntegrityError), transaction.atomic():
        mark(character, ring, "bonus")
    assert WornItem.objects.filter(character=character).count() == 2


def test_method_defaults_to_hand_and_is_unique(character):
    row = CharacterAc.objects.create(character=character)
    assert row.method == "hand"
    with pytest.raises(IntegrityError), transaction.atomic():
        CharacterAc.objects.create(character=character)
    assert set_method(character, "worked").method == "worked"


def test_ac_change_is_append_only(character):
    change = AcChange.objects.create(character=character, kind="worked")
    with pytest.raises(Exception):  # noqa: B017
        change.delete()


def test_models_are_in_the_club_export():
    for name in ("AcChange", "CharacterAc", "WornItem"):
        assert f"character_ac.{name}" in club_export.POLICY


def test_urls_reverse_and_stubs_are_404(client, club, character):
    method = reverse("character_ac:method", args=[club.slug, character.pk])
    worn = reverse("character_ac:worn", args=[club.slug, character.pk, 1])
    assert client.get(method).status_code in (302, 404)
    assert client.get(worn).status_code in (302, 404)
