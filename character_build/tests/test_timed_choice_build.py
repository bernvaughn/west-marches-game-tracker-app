"""Timed feature choices on the character sheet."""

import pytest
from bs4 import BeautifulSoup
from django.core.exceptions import ValidationError
from django.urls import reverse
from playwright.sync_api import sync_playwright

from character_build import build, choices
from character_build.models import CharacterChoice
from character_options.models import FeatureOption, OptionFeature, Species


@pytest.fixture
def timed_feature(character, club):
    species = Species.objects.create(club=club, name="Khoravar")
    character.species_option = species
    character.save()

    def create(**fields):
        return OptionFeature.objects.create(
            club=club, species=species, name="Versatility", choice_count=1, **fields
        )

    return create


@pytest.mark.django_db
@pytest.mark.story("U842")
@pytest.mark.parametrize(
    ("timing", "kind", "value", "text"),
    [
        ("long_rest", "skill", "stealth", "Chosen after each long rest: any skill."),
        ("use", "tool", "disguise_kit", "Chosen at each use: any tool."),
    ],
)
def test_timed_choice_stays_out_of_build(
    character, player, login, timed_feature, timing, kind, value, text
):
    feature = timed_feature(choice_kind=kind, choice_timing=timing)
    url = reverse("characters:detail", args=[character.club.slug, character.pk])
    response = login(player).get(url)
    assert response.status_code == 200
    sheet = BeautifulSoup(response.content, "html.parser")
    row = sheet.select_one(".wm-build-feature:-soup-contains('Versatility')")
    assert row is not None
    assert row.select_one(".wm-build-pick") is None
    assert text in row.get_text(" ", strip=True)
    assert all(slot.feature.pk != feature.pk for slot in build.pending_choices(character))

    with pytest.raises(ValidationError, match=r"This choice is made in the play copy\."):
        choices.validate_pick(character, feature, 0, value)

    old_pick = CharacterChoice.objects.create(
        character=character, feature=feature, slot=0, skill=value
    )
    proficiencies = build.proficiencies(character)
    assert value not in proficiencies.skills
    assert value not in proficiencies.tools
    old_pick.refresh_from_db()


@pytest.mark.browser
@pytest.mark.story("U842")
@pytest.mark.parametrize("width", [390, 1280])
def test_timed_option_line_fits_sheet(character, player, login, timed_feature, live_server, width):
    feature = timed_feature(choice_kind="option", choice_timing="use")
    FeatureOption.objects.create(feature=feature, name="Radiant Soul", sort_order=1)
    FeatureOption.objects.create(feature=feature, name="Heavenly Wings", sort_order=2)
    FeatureOption.objects.create(feature=feature, name="Retired option", is_active=False)
    session_id = login(player).cookies["sessionid"].value
    url = live_server.url + reverse("characters:detail", args=[character.club.slug, character.pk])

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": width, "height": 844})
        page.context.add_cookies(
            [{"name": "sessionid", "value": session_id, "url": live_server.url}]
        )
        assert page.goto(url + "?tab=features").ok
        page.locator(".wm-build-summary").first.click()
        # Wide screens show the line in the detail pane too. Pick the copy a person sees.
        line = page.get_by_text(
            "Chosen at each use: Radiant Soul, Heavenly Wings.", exact=True
        ).locator("visible=true")
        assert line.is_visible()
        assert line.evaluate(
            """line => {
                const box = line.getBoundingClientRect();
                return box.left >= 0 && box.right <= innerWidth
                    && line.scrollWidth <= line.clientWidth;
            }"""
        )
        browser.close()
