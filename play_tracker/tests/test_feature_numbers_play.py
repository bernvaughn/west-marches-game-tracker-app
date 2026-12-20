"""Feature formulas on character sheets, play copies and the GM feature list."""

import pytest
from django.urls import reverse

from character_build.models import CharacterChoice
from character_options.models import CharacterClass, OptionFeature, Subclass
from play_tracker.models import PlayCopy
from play_tracker.tests import factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U774")]


@pytest.fixture
def moon_druid(character, club):
    druid = CharacterClass.objects.create(club=club, name="Druid")
    moon = Subclass.objects.create(club=club, character_class=druid, name="Circle of the Moon")
    slot = OptionFeature.objects.create(
        club=club,
        character_class=druid,
        name="Druid Subclass",
        level=3,
        choice_kind="subclass",
        choice_count=1,
    )
    OptionFeature.objects.create(
        club=club,
        subclass=moon,
        name="Circle Forms",
        level=3,
        formulas=[
            {"name": "Temp HP", "per_level": 3},
            {"name": "Max CR", "per_level": 1, "divisor": 3},
        ],
    )
    character.class_option = druid
    character.level = 3
    character.wisdom = 8
    character.save()
    CharacterChoice.objects.create(character=character, feature=slot, subclass=moon)
    return character, moon


def test_sheet_and_play_copy_show_same_formula_numbers(login, player, club, moon_druid):
    druid, _ = moon_druid
    copy = factories.make_play_copy(druid)
    client = login(player)
    sheet = client.get(reverse("characters:detail", args=[club.slug, druid.pk]))
    play = client.get(reverse("play_tracker:play_copy", args=[club.slug, copy.pk]))
    expected = "Temp HP: 9 · Max CR: 1"
    assert sheet.status_code == play.status_code == 200
    assert expected in sheet.content.decode()
    assert expected in play.content.decode()
    assert "Feature numbers</h3>" in play.content.decode()


def test_get_character_exposes_formula_values(mcp, gm_connection, moon_druid):
    druid, _ = moon_druid
    status, result = mcp(gm_connection[1], "get_character", character_id=druid.pk)
    assert status == 200 and not result.get("isError")
    features = result["structuredContent"]["build"]["features"]
    circle = next(row for row in features if row["name"] == "Circle Forms")
    assert circle["level_values"] == {"Temp HP": "9", "Max CR": "1"}


def test_old_copy_without_feature_numbers_still_opens(login, player, club, moon_druid):
    druid, _ = moon_druid
    copy = factories.make_play_copy(druid)
    del copy.snapshot["reference"]["features"]
    PlayCopy.objects.filter(pk=copy.pk).update(snapshot=copy.snapshot)
    response = login(player).get(reverse("play_tracker:play_copy", args=[club.slug, copy.pk]))
    assert response.status_code == 200
    assert "pc-features-title" not in response.content.decode()


def test_negative_modifier_gives_one_use_on_play_copy(login, player, club, moon_druid):
    druid, _ = moon_druid
    feature = OptionFeature.objects.create(
        club=club,
        character_class=druid.class_option,
        name="Warding Flare",
        uses_kind="ability",
        uses_ability="wisdom",
        recharge="long",
    )
    copy = factories.make_play_copy(druid)
    response = login(player).get(reverse("play_tracker:play_copy", args=[club.slug, copy.pk]))
    assert response.status_code == 200
    html = response.content.decode()
    feature_box = html.split(f'id="pc-box-feature-{feature.pk}"', 1)[1].split("</form>", 1)[0]
    assert "1 of 1 left" in feature_box
    assert feature_box.count('class="wm-pc-circle"') == 1


def test_gm_feature_list_shows_formula_summary(login, club_admin, club, moon_druid):
    _, moon = moon_druid
    url = reverse("character_options:feature_list", args=[club.slug, "subclasses", moon.pk])
    response = login(club_admin).get(url)
    assert response.status_code == 200
    assert "Temp HP: 3 × level; Max CR: level ÷ 3 (round down)" in response.content.decode()


@pytest.mark.story("U795")
def test_table_uses_box_follows_class_level_and_old_snapshot_loads(club, player):
    from accounts.models import Membership
    from play_tracker.tracker import Tracker, snapshot, tracker_for
    from spells.tests import factories as spell_factories

    owner = Membership.objects.get(user=player, club=club)
    wizard_cls = spell_factories.wizard_class(club)
    warlock_cls = spell_factories.warlock_class(club)
    hero = spell_factories.caster(club, owner, [(wizard_cls, 4), (warlock_cls, 2)])
    OptionFeature.objects.create(
        club=club,
        character_class=warlock_cls,
        name="Pool",
        level=1,
        edition=hero.rules_edition,
        uses_kind="table",
        recharge="long",
        resource="focus_points",
        level_table={
            "columns": ["Points"],
            "rows": [
                {"level": 1, "values": ["1"]},
                {"level": 2, "values": ["2"]},
                {"level": 6, "values": ["6"]},
            ],
        },
    )
    tracker = tracker_for(hero)
    box = next(b for b in tracker.boxes if b.label == "Pool")
    assert (box.count, box.resource, box.kind) == (2, "focus_points", "feature_use")
    assert "(Focus Points)" in box.detail
    data = snapshot(tracker)
    for b in data["boxes"]:
        b.pop("resource", None)
    assert all(b.resource == "" for b in Tracker.from_snapshot(data).boxes)
