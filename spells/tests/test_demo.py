import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club
from character_build.build import load_build
from play_tracker import printing
from play_tracker.tracker import tracker_for
from player_characters.models import Character
from spells import demo, pick_service
from spells.models import CharacterSpell, CharacterSpellChange

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1026")]


@pytest.fixture
def seeded():
    call_command("seed_demo")
    club = Club.objects.get(characters__name="Tilda Brightwater")
    tilda = Character.objects.get(club=club, name="Tilda Brightwater")
    aria = Character.objects.get(club=club, name="Aria Windrunner")
    return club, tilda, aria


def _count(character, list_name):
    return CharacterSpell.objects.filter(character=character, list=list_name).count()


def test_seed_demo_chooses_spells(seeded):
    _, tilda, aria = seeded
    assert (_count(tilda, "cantrip"), _count(tilda, "spell")) == (3, 4)
    assert (_count(aria, "cantrip"), _count(aria, "spell")) == (0, 4)
    changes = CharacterSpellChange.objects.filter(character=tilda)
    assert changes.count() == 7
    assert {c.by_id for c in changes} == {tilda.owner_id}


def test_tilda_table_sheet_has_slots_and_spell_rows(seeded, client):
    _, tilda, _ = seeded
    context = printing.sheet_context(tracker_for(tilda), timezone.localdate(), character=tilda)
    assert context["slots"]
    rows = [r for g in context["spell_groups"] for r in g["rows"]]
    assert any("Sacred Flame" in str(r) for r in rows)
    assert any("Bless" in str(r) for r in rows)
    client.force_login(tilda.owner.user)
    response = client.get(reverse("play_tracker:table_sheet", args=[tilda.club.slug, tilda.pk]))
    assert response.status_code == 200
    assert "Sacred Flame" in response.content.decode()


def test_aria_still_has_open_spells(seeded):
    _, _, aria = seeded
    assert pick_service.pending(aria, build=load_build(aria))


def test_second_run_adds_nothing(seeded):
    club, tilda, aria = seeded
    demo.seed(club)
    call_command("seed_demo")
    assert (_count(tilda, "cantrip"), _count(tilda, "spell"), _count(aria, "spell")) == (3, 4, 4)


def test_edited_character_is_left_alone(seeded):
    club, tilda, _ = seeded
    pick = CharacterSpell.objects.filter(character=tilda, list="spell").first()
    pick_service.remove(pick, by=tilda.owner)
    demo.seed(club)
    assert _count(tilda, "spell") == 3
