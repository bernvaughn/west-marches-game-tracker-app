"""Tests for the no-character top bar state."""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from accounts.models import Membership
from player_characters.models import Character


def home(login, user, club):
    return login(user).get(reverse("club_home", args=[club.slug]), follow=True).content.decode()


def bar(body):
    start = body.index('<nav class="site-header')
    return body[start : body.index("</nav>", start)]


@pytest.mark.story("U684")
@pytest.mark.django_db
def test_no_character_top_bar_markup(game_master, club, login):
    """The top bar should show the person icon and tooltip for no-character state."""
    # Sign in as game master with no character
    body = home(login, game_master, club)
    top_bar = bar(body)
    soup = BeautifulSoup(top_bar, "html.parser")

    # Check that the character-name span has the expected attributes
    character_name_span = soup.find("span", class_="navbar-text character-name")
    assert character_name_span is not None

    # Check title attribute
    assert character_name_span["title"] == "No character"

    # Check data-wm-tooltip attribute
    assert character_name_span["data-wm-tooltip"] is not None

    # Check for the person icon
    d_sm_none_span = character_name_span.find("span", class_="d-sm-none")
    assert d_sm_none_span is not None

    # Check that the icon has aria-hidden="true" and focusable="false"
    wm_icon_svg = d_sm_none_span.find("svg", class_="wm-icon")
    assert wm_icon_svg is not None
    assert wm_icon_svg["aria-hidden"] == "true"
    assert wm_icon_svg["focusable"] == "false"

    # Check that the character-name-text span contains "No character"
    character_name_text_span = character_name_span.find("span", class_="character-name-text")
    assert character_name_text_span is not None
    assert character_name_text_span.text == "No character"


@pytest.mark.story("U684")
@pytest.mark.django_db
def test_no_character_top_bar_with_character(game_master, club, login):
    """The top bar should not show the person icon when a character is selected."""
    # Create a character owned by the game_master
    owner = Membership.objects.get(user=game_master, club=club)
    gm_character = Character.objects.create(club=club, owner=owner, name="Gwen")

    # Sign in as game master and select the character
    client = login(game_master)
    response = client.post(
        reverse("characters:select", args=[club.slug]),
        data={"character": gm_character.pk},
        follow=True,
    )
    assert response.status_code == 200

    body = response.content.decode()
    top_bar = bar(body)
    soup = BeautifulSoup(top_bar, "html.parser")

    # Check that the character-name span does not have the person icon
    character_name_span = soup.find("span", class_="navbar-text character-name")
    assert character_name_span is not None

    # Check that the d-sm-none span contains a portrait, not the person icon
    d_sm_none_span = character_name_span.find("span", class_="d-sm-none")
    assert d_sm_none_span is not None
    # The portrait uses wm-portrait class, not wm-icon with #person
    portrait = d_sm_none_span.find("span", class_="wm-portrait")
    assert portrait is not None
    # Verify there's no person icon
    person_icon = d_sm_none_span.find("svg", class_="wm-icon")
    # The portrait may have an svg, but it should not be the person icon
    if person_icon:
        assert "person" not in person_icon.find("use").get("href", "")

    # Check that the character-name-text span contains "Acting as"
    character_name_text_span = character_name_span.find("span", class_="character-name-text")
    assert character_name_text_span is not None
    assert "Acting as" in character_name_text_span.text
