import pytest
from django.core.management import call_command

from accounts.models import Club
from character_build import demo
from character_build.models import CharacterChoice, DeferredChoice

pytestmark = [pytest.mark.story("U708"), pytest.mark.django_db]


def test_picks_are_seeded_once():
    call_command("seed_demo")
    assert CharacterChoice.objects.get().character.name == "Borin Stonefist"
    assert DeferredChoice.objects.get().character.name == "Aria Windrunner"
    demo.seed(Club.objects.get(slug="demo"))
    assert CharacterChoice.objects.count() == 1
    assert DeferredChoice.objects.count() == 1
