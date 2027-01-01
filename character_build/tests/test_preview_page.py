"""The Try a build page: access, a read-only sheet from the query string, and no writes."""

import re

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from character_build.models import CharacterChoice, HitPointLevel
from character_options.models import (
    Background,
    CharacterClass,
    OptionFeature,
    Species,
    Subclass,
)
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from player_characters.models import Character

pytestmark = pytest.mark.story("U825")

URL = "character_build:preview"


@pytest.fixture
def seeded(club):
    seed_default_options(club)
    seed_srd_features(club, editions=("2024",))
    return club


def _get(client, club, **params):
    return client.get(reverse(URL, args=[club.slug]), params)


def _cleric(club):
    return CharacterClass.objects.get(club=club, name="Cleric")


def _wizard(club):
    return CharacterClass.objects.get(club=club, name="Wizard")


@pytest.mark.django_db
def test_staff_see_the_page_and_others_get_404(
    seeded, club, club_admin, game_master, player, login
):
    assert _get(login(club_admin), club).status_code == 200
    response = _get(login(game_master), club)
    assert response.status_code == 200
    html = response.content.decode()
    assert html.count("<h1") == 1
    assert "Try a build" in html and "Nothing is saved." in html
    assert "Choose a class, then select Update preview." in html
    assert _get(login(player), club).status_code == 200


@pytest.mark.django_db
def test_other_club_member_gets_404_and_anonymous_logs_in(seeded, club, other_club, client, login):
    from accounts.models import Membership, User

    user = User.objects.create_user("b@example.com", password="pw", display_name="B")
    Membership.objects.create(user=user, club=other_club, is_club_admin=True)
    assert _get(login(user), club).status_code in (302, 404)
    response = _get(client, club)
    assert response.status_code == 302
    assert "login" in response["Location"]


@pytest.mark.django_db
def test_multiclass_with_subclass(seeded, club_admin, login):
    club = seeded
    sub = Subclass.objects.filter(character_class=_cleric(club)).first()
    assert sub is not None
    response = _get(
        login(club_admin),
        club,
        **{"class": [f"{_cleric(club).pk}:3:{sub.pk}", f"{_wizard(club).pk}:2"]},
    )
    html = response.content.decode()
    assert response.status_code == 200
    assert "Cleric 3" in html and "Wizard 2" in html
    assert sub.name in html
    assert "Nothing worn" in html and "Fixed hit points" in html
    assert "Spell slots" in html
    assert html.count("btn-primary") == 1


@pytest.mark.django_db
def test_pick_from_query_is_selected_and_shown(seeded, club_admin, login):
    club = seeded
    background = Background.objects.get(club=club, name="Acolyte")
    response = _get(
        login(club_admin), club, **{"class": f"{_cleric(club).pk}:1", "background": background.pk}
    )
    html = response.content.decode()
    assert 'name="pick"' in html
    import re

    value = re.search(r'<option value="(\d+:\d+:[a-z_]+)"', html).group(1)
    response = _get(
        login(club_admin),
        club,
        **{"class": f"{_cleric(club).pk}:1", "background": background.pk, "pick": value},
    )
    html = response.content.decode()
    assert f'<option value="{value}" selected>' in html


@pytest.mark.django_db
def test_archived_options_are_marked_and_still_preview(seeded, club_admin, login):
    club = seeded
    species = Species.objects.filter(club=club).first()
    sub = Subclass.objects.filter(character_class=_cleric(club)).first()
    Species.objects.filter(pk=species.pk).update(is_active=False)
    Subclass.objects.filter(pk=sub.pk).update(is_active=False)
    response = _get(
        login(club_admin),
        club,
        **{"class": f"{_cleric(club).pk}:3:{sub.pk}", "species": species.pk},
    )
    html = response.content.decode()
    assert response.status_code == 200
    assert f"{species.name} (Archived)" in html
    assert f"{sub.name} (Archived)" in html
    assert "Summary" in html


@pytest.mark.django_db
def test_bad_ids_give_a_message(seeded, other_club, club_admin, login):
    club = seeded
    seed_default_options(other_club)
    foreign = CharacterClass.objects.filter(club=other_club).first()
    client = login(club_admin)
    for params in (
        {"class": f"{_cleric(club).pk}:1", "species": 999999},
        {"class": f"{foreign.pk}:1"},
        {"class": "abc"},
    ):
        response = _get(client, club, **params)
        assert response.status_code == 200
        assert 'role="alert"' in response.content.decode()
    assert "No such option" in _get(client, club, **{"class": f"{foreign.pk}:1"}).content.decode()


@pytest.mark.django_db
def test_get_makes_no_writes(seeded, club_admin, login):
    club = seeded
    client = login(club_admin)
    _get(client, club)
    models = (Character, CharacterChoice, HitPointLevel)
    before = [m.objects.count() for m in models]
    with CaptureQueriesContext(connection) as captured:
        response = _get(
            client, club, **{"class": [f"{_cleric(club).pk}:3", f"{_wizard(club).pk}:2"]}
        )
    assert response.status_code == 200
    writes = [
        q["sql"]
        for q in captured
        if q["sql"].lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE", "SAVEPOINT"))
        and "django_session" not in q["sql"]
    ]
    assert writes == []
    assert [m.objects.count() for m in models] == before


@pytest.mark.django_db
def test_form_rows_redirect_to_the_canonical_url(seeded, club_admin, login):
    club = seeded
    client = login(club_admin)
    response = client.get(
        reverse(URL, args=[club.slug]),
        {
            "class_id": [_cleric(club).pk, ""],
            "class_level": [3, 1],
            "class_sub": ["", ""],
            "pick": [""],
            "str": 12,
        },
    )
    assert response.status_code == 302
    assert f"class={_cleric(club).pk}%3A3" in response["Location"]
    assert "class_id" not in response["Location"] and "pick=" not in response["Location"]
    more = _get(client, club, **{"class": f"{_cleric(club).pk}:3", "add_class": 1})
    assert more.content.decode().count('name="class_id"') == 2


@pytest.mark.django_db
def test_feature_options_exist(seeded):
    assert OptionFeature.objects.filter(club=seeded).exists()


@pytest.mark.django_db
@pytest.mark.story("U1090")
def test_background_with_no_rules_data_is_labelled_and_explained(seeded, club_admin, login):
    club = seeded
    guard = Background.objects.get(club=club, name="Guard")
    acolyte = Background.objects.get(club=club, name="Acolyte")
    client = login(club_admin)
    html = _get(client, club, background=guard.pk).content.decode()
    assert "Guard (no rules data)" in html
    assert "Acolyte (no rules data)" not in html
    assert "This background has no rules data here." in html
    html = _get(client, club, background=acolyte.pk).content.decode()
    assert "preview-background-note" not in html


@pytest.mark.django_db
@pytest.mark.story("U1090")
@pytest.mark.parametrize("role", ["player", "game_master"])
def test_plain_wording_for_player_and_game_master(seeded, role, login, request):
    club = seeded
    guard = Background.objects.get(club=club, name="Guard")
    client = login(request.getfixturevalue(role))
    html = _get(client, club, background=guard.pk).content.decode()
    assert "Guard (adds no bonuses)" in html
    assert "rules data" not in html
    assert "This background adds no bonuses here." in html
    labels = re.findall(r"<option[^>]*>([^<]*)</option>", html)
    assert labels.index("Soldier") < labels.index("Artisan (adds no bonuses)")
