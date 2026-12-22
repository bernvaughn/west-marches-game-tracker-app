"""Tests for sending characters to Improved Initiative."""

import json

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from character_build.models import CharacterChoice, NumberAdjustment, ProficiencyMark
from character_build.tests import effect_factories as factories
from character_options.effects import normalize
from character_options.models import CharacterClass, Feat, OptionFeature
from play_sessions import initiative
from play_sessions.models import PlayerRSVP, PlaySession
from player_characters.models import Character
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db, pytest.mark.story("U636")]

YES = PlayerRSVP.Answer.YES
MAYBE = PlayerRSVP.Answer.MAYBE
LAUNCH = "https://improvedinitiative.app"


def _user(email):
    return User.objects.create_user(email=email, password="pass12345678")


@pytest.fixture
def setup():
    club = Club.objects.create(name="Init Club", slug="init-club", timezone="UTC")
    gm = Membership.objects.create(user=_user("gm@t.com"), club=club, is_game_master=True)
    session = PlaySession.objects.create(
        club=club, title="S", starts_at=timezone.now() + timezone.timedelta(days=1)
    )
    return club, gm, session


def _player(club, n, answer=None, session=None):
    member = Membership.objects.create(user=_user(f"p{n}@t.com"), club=club)
    if answer is not None:
        PlayerRSVP.objects.create(
            session=session, member=member, answer=answer, answered_by=member.user
        )
    return member


def _char(club, owner, name, **kw):
    return Character.objects.create(name=name, club=club, owner=owner, **kw)


def _url(name, club, session):
    return reverse(f"play_sessions:{name}", kwargs={"club_slug": club.slug, "pk": session.pk})


def _form(html):
    start = html.index('id="initiative-picker"')
    return html[start : html.index("</form>", start)]


def _csp(response):
    return response.headers.get("Content-Security-Policy", "")


def _form_action(response):
    for part in _csp(response).split(";"):
        part = part.strip()
        if part.startswith("form-action"):
            return part
    return ""


def test_initiative_modifier(setup):
    club, gm, _ = setup
    assert initiative.initiative_modifier(_char(club, gm, "A", dexterity=14)) == 2
    assert initiative.initiative_modifier(_char(club, gm, "B", dexterity=9)) == -1
    assert initiative.initiative_modifier(_char(club, gm, "C")) is None


def test_combatant_full_and_blank(setup):
    club, gm, _ = setup
    owner = _player(club, 1)
    full = _char(club, owner, "Wren", armor_class=15, max_hp=27, dexterity=14)
    blank = _char(club, owner, "Bram")
    assert initiative.combatant(club, full) == {
        "Id": f"init-club-character-{full.pk}",
        "Name": "Wren",
        "AC": {"Value": 15},
        "HP": {"Value": 27, "Max": 27},
        "InitiativeModifier": 2,
        "Player": "player",
    }
    assert initiative.combatant(club, blank) == {
        "Id": f"init-club-character-{blank.pk}",
        "Name": "Bram",
        "Player": "player",
    }
    text = initiative.combatants_json(club, [full, blank])
    assert "p1@t.com" not in text
    assert len(json.loads(text)) == 2


def test_picker_order_and_nothing_ticked(client, setup):
    club, gm, session = setup
    other = _player(club, 1)
    maybe = _player(club, 2, MAYBE, session)
    yes = _player(club, 3, YES, session)
    _char(club, other, "Aaa")
    _char(club, maybe, "Bbb")
    _char(club, yes, "Ccc")
    client.force_login(gm.user)
    response = client.get(_url("initiative_picker", club, session))
    assert response.status_code == 200
    html = strip_tokens(response)
    assert html.index("Ccc") < html.index("Bbb") < html.index("Aaa")
    assert "checked" not in _form(html)
    assert "0 characters selected" in html


def test_select_yes_and_per_gm_pick(client, setup):
    club, gm, session = setup
    gm2 = Membership.objects.create(user=_user("gm2@t.com"), club=club, is_game_master=True)
    yes = _player(club, 1, YES, session)
    other = _player(club, 2)
    cy = _char(club, yes, "Yes")
    co = _char(club, other, "Other")
    url = _url("initiative_picker", club, session)

    client.force_login(gm.user)
    client.post(url, {"action": "select_yes"})
    html = _form(client.get(url).content.decode())
    assert html.count(" checked") == 1
    assert "1 character selected" in html

    from django.test import Client

    second = Client()
    second.force_login(gm2.user)
    response = second.post(url, {"action": "next", "characters": [co.pk]})
    assert response.status_code == 302
    assert response.url == _url("initiative_send", club, session)

    send1 = client.get(_url("initiative_send", club, session)).content.decode()
    send2 = second.get(_url("initiative_send", club, session)).content.decode()
    assert f"character-{cy.pk}" in send1 and f"character-{co.pk}" not in send1
    assert f"character-{co.pk}" in send2 and f"character-{cy.pk}" not in send2


def test_next_without_ticks_stays(client, setup):
    club, gm, session = setup
    client.force_login(gm.user)
    response = client.post(_url("initiative_picker", club, session), {"action": "next"})
    assert response.url == _url("initiative_picker", club, session)
    response = client.get(_url("initiative_send", club, session))
    assert response.status_code == 302


def test_send_page_form_and_csp(client, setup):
    club, gm, session = setup
    owner = _player(club, 1)
    c = _char(club, owner, "Wren", armor_class=15, max_hp=27, dexterity=14)
    client.force_login(gm.user)
    client.post(_url("initiative_picker", club, session), {"action": "next", "characters": [c.pk]})
    response = client.get(_url("initiative_send", club, session))
    html = response.content.decode()
    assert 'action="https://improvedinitiative.app/launchencounter/"' in html
    assert 'target="_blank"' in html and 'rel="noopener"' in html
    assert 'name="Combatants"' in html
    form = html[
        html.index("launchencounter") : html.index("</form>", html.index("launchencounter"))
    ]
    assert "csrfmiddlewaretoken" not in form
    assert "replaces the encounter" in html
    action = _form_action(response)
    assert "'self'" in action and LAUNCH in action
    assert action.replace("form-action", "").split() == ["'self'", LAUNCH]
    assert "<script>" not in html


def test_other_pages_keep_self_only(client, setup):
    club, gm, session = setup
    client.force_login(gm.user)
    for name in ("initiative_picker", "session_detail"):
        response = client.get(_url(name, club, session))
        assert _form_action(response) == "form-action 'self'"


def test_players_are_refused(client, setup):
    club, gm, session = setup
    player = _player(club, 1)
    other_club = Club.objects.create(name="Other", slug="other", timezone="UTC")
    other_gm = Membership.objects.create(
        user=_user("og@t.com"), club=other_club, is_game_master=True
    )
    picker = _url("initiative_picker", club, session)
    send = _url("initiative_send", club, session)
    for user in (player.user, other_gm.user):
        client.force_login(user)
        assert client.get(picker).status_code in (403, 404)
        assert client.post(picker, {"action": "next"}).status_code in (403, 404)
        assert client.get(send).status_code in (403, 404)


def test_session_section_visibility(client, setup):
    club, gm, session = setup
    admin = Membership.objects.create(user=_user("ad@t.com"), club=club, is_club_admin=True)
    player = _player(club, 1)
    for member, shown in ((gm, True), (admin, True), (player, False)):
        client.force_login(member.user)
        html = client.get(_url("session_detail", club, session)).content.decode()
        assert ("Send to Improved Initiative" in html) is shown
        if shown:
            assert "replaces the encounter" in html


def test_query_count_is_flat(client, setup):
    club, gm, session = setup
    client.force_login(gm.user)
    counts = []
    client.get(_url("initiative_picker", club, session))  # warm per-process caches
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    for n in (5, 60):
        for i in range(n if not counts else 55):
            owner = _player(club, f"{n}-{i}", YES, session)
            _char(club, owner, f"C{n}-{i}", armor_class=12, max_hp=10, dexterity=12)
        with CaptureQueriesContext(connection) as ctx:
            client.get(_url("initiative_picker", club, session))
        counts.append(len(ctx))
    assert counts[0] == counts[1]
    assert counts[1] <= 30


U717 = "U717"
ADVANTAGE = [{"target": "initiative", "amount": "advantage"}]


def _hero(club, owner, name="Hero", *, effects=None, **kw):
    """A fighter with a feat slot and, optionally, a feature with `effects`."""
    kw.setdefault("dexterity", 14)
    character = _char(club, owner, name, level=3, armor_class=15, max_hp=20, **kw)
    fighter = CharacterClass.objects.get_or_create(club=club, name="Fighter")[0]
    slot = OptionFeature.objects.get_or_create(
        club=club,
        character_class=fighter,
        name="Feat slot",
        level=1,
        choice_kind="feat",
        choice_count=1,
    )[0]
    character.class_option = fighter
    character.save()
    if effects:
        OptionFeature.objects.create(
            club=club,
            character_class=fighter,
            name=f"Granted {name}",
            level=1,
            effects=normalize(effects),
        )
    character.slot = slot
    return character


def _alert(club):
    return Feat.objects.filter(club=club, name="Alert 2014").first() or factories.alert_2014(club)


def _combatant(club, character):
    return json.loads(initiative.combatants_json(club, [character]))[0]


@pytest.mark.story(U717)
def test_adjustment_line_changes_the_modifier(setup):
    club, gm, _ = setup
    hero = _hero(club, gm)
    NumberAdjustment.objects.create(character=hero, target="initiative", key="", amount=3, note="n")
    data = _combatant(club, hero)
    assert data["InitiativeModifier"] == 5
    assert "InitiativeAdvantage" not in data


@pytest.mark.story(U717)
def test_alert_feat_adds_five(setup):
    club, gm, _ = setup
    hero = _hero(club, gm)
    CharacterChoice.objects.create(character=hero, feature=hero.slot, slot=0, feat=_alert(club))
    assert _combatant(club, hero)["InitiativeModifier"] == 7


@pytest.mark.story(U717)
def test_advantage_is_sent_only_when_set(setup):
    club, gm, _ = setup
    hero = _hero(club, gm, "Quick", effects=ADVANTAGE)
    plain = _char(club, gm, "Plain", dexterity=14, armor_class=15, max_hp=20)
    assert _combatant(club, hero)["InitiativeAdvantage"] is True
    assert initiative.initiative_advantage(hero) is True
    assert "InitiativeAdvantage" not in _combatant(club, plain)
    assert initiative.initiative_advantage(plain) is False


@pytest.mark.story(U717)
def test_blank_dexterity_sends_neither_key(setup):
    club, gm, _ = setup
    hero = _hero(club, gm, effects=ADVANTAGE, dexterity=None)
    data = _combatant(club, hero)
    assert "InitiativeModifier" not in data
    assert "InitiativeAdvantage" not in data


@pytest.mark.story(U717)
def test_pages_mark_advantage(client, setup):
    club, gm, session = setup
    owner = _player(club, "adv", YES, session)
    _hero(club, owner, effects=ADVANTAGE)
    client.force_login(gm.user)
    assert "Init +2 adv." in client.get(_url("initiative_picker", club, session)).content.decode()
    client.post(_url("initiative_picker", club, session), {"action": "select_yes"})
    html = client.get(_url("initiative_send", club, session)).content.decode()
    assert "Init +2 adv." in html


def _rich_characters(club, session, count, tag):
    for i in range(count):
        owner = _player(club, f"{tag}-{i}", YES, session)
        hero = _hero(club, owner, f"R{tag}-{i}", effects=ADVANTAGE)
        CharacterChoice.objects.create(character=hero, feature=hero.slot, slot=0, feat=_alert(club))
        ProficiencyMark.objects.create(character=hero, kind="skill", key="perception")
        NumberAdjustment.objects.create(
            character=hero, target="initiative", key="", amount=1, note="n"
        )


def _count(client, url, method="get", data=None):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    with CaptureQueriesContext(connection) as ctx:
        getattr(client, method)(url, data or {})
    return len(ctx)


@pytest.mark.story(U717)
def test_query_count_is_flat_with_worked_numbers(client, setup):
    club, gm, session = setup
    client.force_login(gm.user)
    url = _url("initiative_picker", club, session)
    client.get(url)
    counts = []
    for n, tag in ((5, "a"), (55, "b")):
        _rich_characters(club, session, n, tag)
        counts.append(_count(client, url))
    assert counts[0] == counts[1]
    assert counts[1] <= 30


@pytest.mark.story(U717)
def test_picker_post_query_count_is_small(client, setup):
    club, gm, session = setup
    client.force_login(gm.user)
    _rich_characters(club, session, 60, "p")
    url = _url("initiative_picker", club, session)
    assert _count(client, url, "post", {"action": "select_yes"}) <= 30


@pytest.mark.story("U729")
def test_worked_ac_shows_in_row_and_export(setup):
    from character_ac.tests.factories import give, make_armor, mark, set_method

    club, gm, _ = setup
    owner = _player(club, 1)
    hero = _char(club, owner, "Wren", armor_class=10, dexterity=14)
    plate = make_armor(club, "Chain Mail", 16, "none")
    give(hero, plate)
    mark(hero, plate, "armor")
    set_method(hero, "worked")
    assert initiative.combatant(club, hero)["AC"] == {"Value": 16}
    assert initiative._row(hero, "yes", {hero.pk})["ac"] == 16


@pytest.mark.story("U742")
def test_combatant_uses_the_worked_max_hp(setup):
    from character_build.tests import hp_factories

    club, gm, _session = setup
    owner = _player(club, 1)
    fighter = hp_factories.new_fighter(club, owner, level=1)
    fighter.constitution = 14
    fighter.save()
    data = initiative.combatant(club, fighter)
    assert data["HP"] == {"Value": 12, "Max": 12}


@pytest.mark.story("U878")
def test_blank_ac_with_worn_armor_sends_the_worked_ac(club, character):
    from character_ac.tests.factories import give, make_armor, mark

    character.armor_class = None
    character.dexterity = 10
    character.save()
    chain = make_armor(club, "Chain Mail", 16, "none")
    give(character, chain)
    mark(character, chain, "armor")
    assert initiative.combatant(club, character)["AC"] == {"Value": 16}
    assert initiative._row(character, "x", set())["ac"] == 16
