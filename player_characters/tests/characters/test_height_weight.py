import pytest
from django.urls import reverse

pytestmark = pytest.mark.story("U2413")

HEIGHT_ERROR = "Enter a height from 1 inch to 30 feet."
WEIGHT_ERROR = "Enter a weight from 1 to 5,000 lb."


def url(character, page):
    return reverse(f"characters:{page}", args=[character.club.slug, character.pk])


def post(client, character, page, **extra):
    data = {"name": character.name, "description": "", **extra}
    return client.post(url(character, page), data)


@pytest.mark.parametrize("page", ["edit", "setup_about"])
def test_form_shows_appearance_group(login, player, character, page):
    html = login(player).get(url(character, page)).content.decode()
    assert "<legend>Appearance</legend>" in html
    assert html.index('name="height_feet"') < html.index('name="weight_lb"')
    assert html.index('name="weight_lb"') < html.index('name="physical_description"')
    assert 'id="appearance-guide"' in html


@pytest.mark.parametrize("page", ["edit", "setup_about"])
def test_save_and_reload(login, player, character, page):
    client = login(player)
    response = post(client, character, page, height_feet="5", height_inches="2", weight_lb="150")
    assert response.status_code == 302
    character.refresh_from_db()
    assert (character.height_in, character.weight_lb) == (62, 150)
    html = client.get(url(character, page)).content.decode()
    assert 'name="height_feet"' in html
    assert 'value="5"' in html and 'value="2"' in html and 'value="150"' in html


@pytest.mark.parametrize("page", ["edit", "setup_about"])
def test_blank_stores_null(login, player, character, page):
    character.height_in, character.weight_lb = 62, 150
    character.save()
    assert post(login(player), character, page).status_code == 302
    character.refresh_from_db()
    assert (character.height_in, character.weight_lb) == (None, None)


@pytest.mark.parametrize("page", ["edit", "setup_about"])
def test_inches_only(login, player, character, page):
    post(login(player), character, page, height_feet="0", height_inches="11")
    character.refresh_from_db()
    assert character.height_in == 11


@pytest.mark.parametrize("page", ["edit", "setup_about"])
@pytest.mark.parametrize(
    ("data", "field", "message"),
    [
        ({"height_feet": "31", "height_inches": "0"}, "height_feet", HEIGHT_ERROR),
        ({"height_feet": "0", "height_inches": "0"}, "height_feet", HEIGHT_ERROR),
        ({"weight_lb": "5001"}, "weight_lb", WEIGHT_ERROR),
        ({"weight_lb": "0"}, "weight_lb", WEIGHT_ERROR),
    ],
)
def test_impossible_values_refused(login, player, character, page, data, field, message):
    response = post(login(player), character, page, **data)
    assert response.status_code == 200
    assert response.context["form"].errors[field] == [message]
    character.refresh_from_db()
    assert (character.height_in, character.weight_lb) == (None, None)


@pytest.mark.parametrize("page", ["edit", "setup_about"])
@pytest.mark.parametrize("who", ["player", "game_master", "club_admin"])
def test_editors_can_save(login, request, character, page, who):
    post(login(request.getfixturevalue(who)), character, page, height_feet="6", weight_lb="200")
    character.refresh_from_db()
    assert (character.height_in, character.weight_lb) == (72, 200)


@pytest.mark.parametrize("page", ["edit", "setup_about"])
def test_other_player_refused(login, other_player, character, page):
    response = post(login(other_player), character, page, height_feet="6", weight_lb="200")
    assert response.status_code == 403
    character.refresh_from_db()
    assert (character.height_in, character.weight_lb) == (None, None)
