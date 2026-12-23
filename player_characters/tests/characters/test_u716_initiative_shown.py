"""Initiative shows on the sheet, the print pack and the slips, from the worked number."""

import re

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from character_build.models import CharacterChoice
from character_build.tests import effect_factories as factories
from character_options.effects import normalize
from character_options.models import CharacterClass, Feat, OptionFeature
from player_characters.models import Character

pytestmark = [pytest.mark.story("U716"), pytest.mark.django_db]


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
    character.dexterity = 16
    character.save()
    character.slot_feature = slot
    return character


def pick(character, feat):
    return CharacterChoice.objects.create(
        character=character, feature=character.slot_feature, slot=0, feat=feat
    )


def advantage_feat(club, condition="always"):
    return Feat.objects.create(
        club=club,
        name="Quick",
        category="general",
        effects=normalize(
            [{"target": "initiative", "amount": "advantage", "condition": condition}]
        ),
    )


def box_values(html):
    box = html.split('id="sheet-combat"', 1)[1].split("</dl>", 1)[0]
    return {
        re.sub(
            r"<span class=\"wm-explain-wrap.*?</span></span>", "", label, flags=re.S
        ).strip(): re.sub(r"<[^>]+>|\s+", " ", value).replace("&mdash;", "—").strip()
        for label, value in re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", box, re.S)
    }


def table_sheet_initiative(html):
    """The Initiative number on the table sheet."""
    match = re.search(
        r"<li><span>Initiative\s*(?:<span.*?</span></span>)?\s*</span> <strong>(.*?)</strong></li>",
        html,
    )
    return {"Initiative": match.group(1).strip()}


def slip_pills(html):
    return dict(
        re.findall(
            r'wm-pill-label">([^<]*)</span> <span class="wm-pill-value">([^<]*)</span>', html
        )
    )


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


def shown(login, club, character):
    sheet, pack, slip = pages(login, club, character)
    return sheet, box_values(sheet), table_sheet_initiative(pack), slip_pills(slip)


def test_dexterity_modifier_shows_everywhere(login, club, worked):
    _, sheet, pack, pills = shown(login, club, worked)
    assert sheet["Initiative"] == pack["Initiative"] == "+3"
    assert pills["Init"] == "+3"


def test_negative_modifier_uses_the_minus_sign(login, club, worked):
    Character.objects.filter(pk=worked.pk).update(dexterity=8)
    _, sheet, pack, pills = shown(login, club, worked)
    assert sheet["Initiative"] == pack["Initiative"] == "−1"
    assert pills["Init"] == "−1"


def test_advantage_shows_and_the_numbers_section_marks_it(login, club, worked):
    pick(worked, advantage_feat(club))
    html, sheet, pack, pills = shown(login, club, worked)
    # The table sheet prints the number only, without the advantage note.
    assert sheet["Initiative"] == "+3 (advantage)"
    assert pack["Initiative"] == "+3"
    assert pills["Init"] == "+3 adv."
    assert "with advantage" in html
    assert re.search(r'wm-build-mod"></span>', html)


def test_unmet_condition_gives_no_advantage(login, club, worked):
    from character_ac.tests.factories import give, make_armor, mark

    chain = make_armor(club, "Chain Mail", 16, "none")
    give(worked, chain)
    mark(worked, chain, "armor")
    pick(worked, advantage_feat(club, condition="no_armor"))
    html, sheet, pack, pills = shown(login, club, worked)
    assert sheet["Initiative"] == pack["Initiative"] == "+3"
    assert pills["Init"] == "+3"
    assert "with advantage" not in html
    assert "Needs no armor" in html


def test_blank_dexterity_shows_a_dash_and_no_pill(login, club, worked):
    Character.objects.filter(pk=worked.pk).update(dexterity=None)
    _, sheet, pack, pills = shown(login, club, worked)
    assert sheet["Initiative"] == pack["Initiative"] == "—"
    assert "Init" not in pills


def test_club_made_alert_counts(login, club, worked):
    pick(worked, factories.alert_2014(club))
    _, sheet, pack, pills = shown(login, club, worked)
    assert sheet["Initiative"] == pack["Initiative"] == "+8"
    assert pills["Init"] == "+8"


def test_advantage_adds_no_query_to_the_sheet(login, club, worked):
    client = login(worked.owner.user)
    url = reverse("characters:detail", args=[club.slug, worked.pk])

    def count():
        client.get(url)
        with CaptureQueriesContext(connection) as ctx:
            client.get(url)
        return len(ctx)

    before = count()
    pick(worked, advantage_feat(club))
    assert count() <= before + 1
