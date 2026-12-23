"""The GM table roster views: access, saving, Clear and the links in."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from play_sessions.models import PlaySession
from play_tracker.models import PlayCopy, RosterRow
from player_characters.models import Character

pytestmark = pytest.mark.django_db

S_SEE, S_TRACK = "U1026", "U1027"


@pytest.fixture
def session(club):
    return PlaySession.objects.create(club=club, title="Night", starts_at=timezone.now())


@pytest.fixture
def gm(login, game_master):
    return login(game_master)


def _url(name, club, *args):
    return reverse(f"play_tracker:{name}", args=[club.slug, *args])


def _save(client, club, session, characters=(), **data):
    url = _url("roster_save", club, session.pk)
    if characters:
        url += "?" + "&".join(f"characters={c.pk}" for c in characters)
    return client.post(url, data)


@pytest.mark.story(S_SEE)
@pytest.mark.parametrize("who", ["player", "other_club_gm", "anon"])
def test_refused_on_every_view(who, club, other_club, session, character, login, player, client):
    if who == "player":
        c = login(player)
    elif who == "other_club_gm":
        c = login(
            _gm_of(other_club),
        )
    else:
        c = client
    urls = [
        (_url("roster", club, session.pk), "get"),
        (_url("roster_save", club, session.pk), "post"),
        (_url("roster_clear", club, session.pk), "get"),
        (_url("roster_clear", club, session.pk), "post"),
        (_url("roster_paper", club) + f"?characters={character.pk}", "get"),
    ]
    for url, method in urls:
        resp = getattr(c, method)(url)
        assert resp.status_code in (302, 403, 404), url
        if who != "anon":
            assert resp.status_code in (403, 404), url
    assert not RosterRow.objects.exists()


def _gm_of(club):
    from accounts.models import User

    user = User.objects.create_user("gm2@example.com", password="pw", display_name="GM2")
    Membership.objects.create(user=user, club=club, is_game_master=True)
    return user


@pytest.mark.story(S_SEE)
def test_gm_sees_rows_and_guests(gm, club, session, character):
    resp = gm.get(_url("roster", club, session.pk) + f"?characters={character.pk}")
    assert resp.status_code == 200
    body = resp.content.decode()
    assert "Aria" in body
    assert body.count('id="row-g') == 4
    assert f'id="row-c{character.pk}"' in body


@pytest.mark.story(S_SEE)
def test_paper_page_is_read_only(gm, club, character):
    resp = gm.get(_url("roster_paper", club) + f"?characters={character.pk}")
    body = resp.content.decode()
    assert "Open the roster from a session to save what you type." in body
    assert "Aria" in body
    assert "<form" not in body.split("<tbody>")[1]


@pytest.mark.story(S_TRACK)
def test_saved_values_show_after_fresh_get(gm, club, session, character):
    key = f"c{character.pk}"
    for field, value in [("initiative", "17"), ("current_hp", "5"), ("notes", "Hasted")]:
        resp = _save(gm, club, session, [character], key=key, field=field, value=value)
        assert resp.status_code == 302
        assert resp["Location"].endswith(f"#row-{key}")
    _save(gm, club, session, [character], key=key, field="conditions", value=["prone", "blinded"])
    _save(gm, club, session, key="g2", field="label", value="Goblin")
    row = RosterRow.objects.get(session=session, character=character)
    assert (row.initiative_roll, row.current_hp, row.notes) == (17, 5, "Hasted")
    assert row.conditions == ["blinded", "prone"]
    body = gm.get(_url("roster", club, session.pk) + f"?characters={character.pk}").content.decode()
    assert "Hasted" in body
    assert 'value="Goblin"' in body
    assert 'value="17"' in body


@pytest.mark.story(S_TRACK)
def test_hp_minus_never_below_zero(gm, club, session, character):
    key = f"c{character.pk}"
    _save(gm, club, session, [character], key=key, field="current_hp", value="3")
    _save(gm, club, session, [character], key=key, op="minus", amount="10")
    assert RosterRow.objects.get(session=session, character=character).current_hp == 0
    _save(gm, club, session, [character], key=key, op="plus")
    assert RosterRow.objects.get(session=session, character=character).current_hp == 1


@pytest.mark.story(S_TRACK)
def test_fetch_gets_fragment_and_bad_input_400(gm, club, session, character):
    key = f"c{character.pk}"
    url = _url("roster_save", club, session.pk) + f"?characters={character.pk}"
    resp = gm.post(url, {"key": key, "field": "notes", "value": "x"}, HTTP_X_REQUESTED_WITH="fetch")
    assert resp.status_code == 200
    assert f'id="row-{key}"' in resp.content.decode()
    bad = gm.post(url, {"key": key, "field": "initiative", "value": "abc"}, HTTP_HX_REQUEST="true")
    assert bad.status_code == 400
    plain = gm.post(url, {"key": key, "field": "initiative", "value": "abc"})
    assert plain.status_code == 302


@pytest.mark.story(S_TRACK)
def test_other_clubs_character_refused(gm, club, other_club, session, other_player):
    owner = Membership.objects.create(user=other_player, club=other_club)
    foreign = Character.objects.create(club=other_club, owner=owner, name="Zed")
    resp = _save(gm, club, session, [foreign], key=f"c{foreign.pk}", field="notes", value="x")
    assert resp.status_code == 302
    assert not RosterRow.objects.exists()
    fetch = gm.post(
        _url("roster_save", club, session.pk) + f"?characters={foreign.pk}",
        {"key": f"c{foreign.pk}", "field": "notes", "value": "x"},
        HTTP_X_REQUESTED_WITH="fetch",
    )
    assert fetch.status_code == 400


@pytest.mark.story(S_TRACK)
def test_clear_needs_post_and_keeps_other_sessions(gm, club, session, character):
    other = PlaySession.objects.create(club=club, title="Other", starts_at=timezone.now())
    key = f"c{character.pk}"
    _save(gm, club, session, [character], key=key, field="notes", value="keep me not")
    _save(gm, club, other, [character], key=key, field="notes", value="stay")
    resp = gm.get(_url("roster_clear", club, session.pk))
    assert "Clear initiative, HP, conditions and notes for this fight?" in resp.content.decode()
    assert RosterRow.objects.get(session=session).notes == "keep me not"
    assert gm.post(_url("roster_clear", club, session.pk)).status_code == 302
    assert RosterRow.objects.get(session=session).notes == ""
    assert RosterRow.objects.get(session=other).notes == "stay"


@pytest.mark.story(S_TRACK)
def test_sort_by_initiative(gm, club, session, character):
    _save(gm, club, session, key="g1", field="label", value="Ogre")
    _save(gm, club, session, key="g1", field="initiative", value="20")
    body = gm.get(_url("roster", club, session.pk) + f"?characters={character.pk}&sort=initiative")
    html = body.content.decode()
    assert html.index('id="row-g1"') < html.index(f'id="row-c{character.pk}"')


@pytest.mark.story(S_TRACK)
def test_save_leaves_character_and_copies_alone(gm, club, session, character):
    before = Character.objects.filter(pk=character.pk).values().get()
    copies = list(PlayCopy.objects.values_list("pk", "updated_at"))
    _save(gm, club, session, [character], key=f"c{character.pk}", field="notes", value="x")
    assert Character.objects.filter(pk=character.pk).values().get() == before
    assert list(PlayCopy.objects.values_list("pk", "updated_at")) == copies


@pytest.mark.story(S_SEE)
def test_links_in(gm, login, player, club, session, character):
    detail = gm.get(reverse("play_sessions:session_detail", args=[club.slug, session.pk]))
    assert _url("roster", club, session.pk) in detail.content.decode()
    sheets = gm.get(_url("table_sheets", club) + f"?session={session.pk}").content.decode()
    assert "Open table roster" in sheets
    assert _url("roster", club, session.pk) in sheets
    plain = gm.get(_url("table_sheets", club)).content.decode()
    assert _url("roster_paper", club) in plain
    assert "Open table roster" not in login(player).get(_url("table_sheets", club)).content.decode()


@pytest.mark.story(S_TRACK)
def test_hp_save_is_first_submit_so_enter_saves(gm, club, session, character):
    body = gm.get(_url("roster", club, session.pk) + f"?characters={character.pk}").content.decode()
    row = body.split(f'id="row-c{character.pk}"')[1].split("</tr>")[0]
    hp_form = row.split('name="op" value="minus"')[0].rsplit("<form", 1)[1]
    assert 'name="field" value="current_hp"' in hp_form
    assert 'value="current_hp">Save' in hp_form
