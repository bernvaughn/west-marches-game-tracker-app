"""The combat box, print pack and slips show the worked AC, max HP and passive Perception."""

import re

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from character_build.models import CharacterChoice, NumberAdjustment
from character_build.tests import effect_factories as factories
from character_options.models import CharacterClass, OptionFeature
from player_characters.models import Character

pytestmark = [pytest.mark.story("U634"), pytest.mark.django_db]


@pytest.fixture
def worked(club, character):
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    slot = OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Feat slot",
        level=1,
        choice_kind="feat",
        choice_count=1,
    )
    character.class_option = fighter
    character.level = 3
    character.max_hp = 20
    character.armor_class = 15
    character.wisdom = 16
    character.save()
    character.slot_feature = slot
    return character


def pick(character, feat, *, pre=False):
    return CharacterChoice.objects.create(
        character=character,
        feature=character.slot_feature,
        slot=0,
        feat=feat,
        pre_automation=pre,
    )


def combat_box(html):
    return html.split('id="sheet-combat"', 1)[1].split("</dl>", 1)[0]


def box_values(html):
    box = combat_box(html)
    return {
        re.sub(
            r"<span class=\"wm-explain-wrap.*?</span></span>", "", label, flags=re.S
        ).strip(): re.sub(r"<[^>]+>|\s+", " ", value).replace("&mdash;", "—").strip()
        for label, value in re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", box, re.S)
    }


def table_sheet_values(html):
    """The table sheet's AC, Passive Perception and Max HP, keyed like the sheet's combat box."""
    values = {
        label: value.strip()
        for label, value in re.findall(
            r"<li><span>(AC|Passive Perception)\s*(?:<span.*?</span></span>)?\s*</span>"
            r" <strong>(.*?)</strong></li>",
            html,
        )
    }
    max_hp = re.search(r'<p class="wm-ts-max">Max (\d+)</p>', html)
    values["Max HP"] = max_hp.group(1) if max_hp else "—"
    return values


def pages(login, club, character):
    client = login(character.owner.user)
    sheet = client.get(reverse("characters:detail", args=[club.slug, character.pk]))
    pack = client.get(reverse("characters:print_session_pack", args=[club.slug, character.pk]))
    slip = client.get(
        reverse("characters:slips_print", args=[club.slug]) + f"?characters={character.pk}"
    )
    for response in (sheet, pack, slip):
        assert response.status_code == 200
    return sheet.content.decode(), pack.content.decode(), slip.content.decode()


def slip_pills(html):
    return dict(
        re.findall(
            r'wm-pill-label">([^<]*)</span> <span class="wm-pill-value">([^<]*)</span>', html
        )
    )


def shown(login, club, character):
    sheet, pack, slip = pages(login, club, character)
    return box_values(sheet), table_sheet_values(pack), slip


def test_tough_raises_max_hp_everywhere(login, club, worked):
    pick(worked, factories.tough(club))
    sheet, pack, slip = shown(login, club, worked)
    assert sheet["Max HP"] == pack["Max HP"] == "26"
    assert slip_pills(slip)["Max HP"] == "26"


def test_observant_raises_passive_perception_everywhere(login, club, worked):
    pick(worked, factories.observant(club))
    sheet, pack, slip = shown(login, club, worked)
    assert sheet["Passive Perception"].startswith("18")
    assert pack["Passive Perception"] == "18"
    assert slip_pills(slip)["Passive Perc."] == "18"


def test_adjustment_shows_everywhere(login, club, worked):
    NumberAdjustment.objects.create(character=worked, target="ac", amount=1, note="Shield spell")
    sheet, pack, slip = shown(login, club, worked)
    assert sheet["AC"] == pack["AC"] == "16"
    assert slip_pills(slip)["AC"] == "16"


def test_hand_numbers_stay_with_an_older_pick_but_passive_perception_counts(login, club, worked):
    OptionFeature.objects.filter(pk=worked.slot_feature.pk).update(choice_count=2)
    pick(worked, factories.tough(club), pre=True)
    pick_two = CharacterChoice.objects.create(
        character=worked,
        feature=worked.slot_feature,
        slot=1,
        feat=factories.observant(club),
        pre_automation=True,
    )
    assert pick_two.pre_automation
    sheet, pack, slip = shown(login, club, worked)
    assert (sheet["AC"], sheet["Max HP"]) == ("15", "20")
    assert (pack["AC"], pack["Max HP"]) == ("15", "20")
    assert sheet["Passive Perception"].startswith("18")
    assert pack["Passive Perception"] == "18"
    pills = slip_pills(slip)
    assert (pills["AC"], pills["Max HP"], pills["Passive Perc."]) == ("15", "20", "18")


def test_blank_base_shows_a_dash_and_slip_leaves_pills_out(login, club, worked):
    Character.objects.filter(pk=worked.pk).update(armor_class=None, max_hp=None, wisdom=None)
    sheet, pack, slip = shown(login, club, worked)
    for values in (sheet, pack):
        assert values["AC"] == values["Max HP"] == values["Passive Perception"] == "—"
    pills = slip_pills(slip)
    for label in ("AC", "Max HP", "Passive Perc."):
        assert label not in pills


def test_slip_cost_per_character_is_bounded(login, club, worked, player):
    def count(characters):
        ids = "&".join(f"characters={c.pk}" for c in characters)
        url = reverse("characters:slips_print", args=[club.slug]) + "?" + ids
        client = login(player)
        client.get(url)
        with CaptureQueriesContext(connection) as ctx:
            client.get(url)
        return len(ctx)

    extra = [
        Character.objects.create(club=club, owner=worked.owner, name=f"Extra {i}", max_hp=5)
        for i in range(2)
    ]
    one = count([worked])
    three = count([worked, *extra])
    assert three - one <= 2 * 10


@pytest.mark.story("U882")
def test_blank_ac_with_worn_armor_matches_on_sheet_pack_and_slip(login, club, worked):
    from character_ac.tests.factories import give, make_armor, mark

    Character.objects.filter(pk=worked.pk).update(armor_class=None)
    chain = make_armor(club, "Chain Mail", 16, "none")
    give(worked, chain)
    mark(worked, chain, "armor")
    sheet, pack, slip = shown(login, club, worked)
    assert sheet["AC"] == pack["AC"] == "16"
    assert slip_pills(slip)["AC"] == "16"
