from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts import hints
from downtime import services
from quests.models import Quest, QuestRequirement, QuestReward
from rewards.models import OutsideRewardsDismissal

pytestmark = [pytest.mark.django_db, pytest.mark.story("U583")]


def url(name, club, *args):
    return reverse(f"downtime:{name}", args=[club.slug, *args])


@pytest.fixture
def result(character, action, entries):
    services.award(character, 3)
    return services.spend(character, action, None)


def _page(client, club, result, query=""):
    return client.get(url("result", club, result.pk) + query).content.decode()


def test_take_another_job_shows_with_points(login, club, player, result):
    body = _page(login(player), club, result)
    assert "Start another action (" in body
    assert "points left)" in body or "point left)" in body
    assert url("play", club) in body


def test_no_take_another_job_without_points(login, club, player, character, action, entries):
    services.award(character, action.cost)
    res = services.spend(character, action, None)
    assert services.balance(character) < action.cost
    body = _page(login(player), club, res)
    assert "Start another action" not in body


def _strip(body):
    return body.split("data-next-todo")[1].split("</div>")[0]


def _only_describe_left(character):
    """Clear the reward prompt and the description so the describe prompt is the last one."""
    OutsideRewardsDismissal.objects.get_or_create(character=character)
    fields = {
        "char_class": "Fighter",
        "species": "Human",
        "background": "Soldier",
        "level": 1,
        "max_hp": 10,
        "armor_class": 12,
        "strength": 10,
        "dexterity": 14,
        "constitution": 12,
        "intelligence": 13,
        "wisdom": 15,
        "charisma": 11,
        "description": "",
        "physical_description": "",
    }
    for name, value in fields.items():
        setattr(character, name, value)
    character.save(update_fields=list(fields))


def test_ready_for_next_session_when_nothing_left(login, club, player, character, result):
    hints.dismiss(character.owner, "todo:describe", character)
    OutsideRewardsDismissal.objects.get_or_create(character=character)
    body = _page(login(player), club, result)
    assert "Next on your list" in body
    assert "downtime" not in body.split("data-next-todo")[1].split("</div>")[0].lower()


@pytest.mark.story("U2488")
def test_describe_prompt_shows_when_main_items_are_done(login, club, player, character, result):
    _only_describe_left(character)
    strip = _strip(_page(login(player), club, result))
    assert "Describe your character" in strip
    assert "Write a short description" not in strip


@pytest.mark.story("U2488")
def test_describe_prompt_hidden_after_dismissal(login, club, player, character, result):
    _only_describe_left(character)
    hints.dismiss(character.owner, "todo:describe", character)
    assert "Describe your character" not in _strip(_page(login(player), club, result))


@pytest.mark.story("U2488")
def test_describe_prompt_waits_for_main_items(login, club, player, character, result):
    _only_describe_left(character)
    character.level = None
    character.save(update_fields=["level"])
    strip = _strip(_page(login(player), club, result))
    assert "Describe your character" not in strip
    assert "level" in strip.lower()


def test_next_row_is_first_undone(login, club, player, character, item, result):
    quest = Quest.objects.create(
        club=club, name="Rope job", start_date=timezone.localdate() - timedelta(days=7)
    )
    QuestReward.objects.create(quest=quest, coins=10)
    QuestRequirement.objects.create(quest=quest, item=item, quantity=1)
    from ledger.services import Line, record

    record(character, "award", [Line(item=item, quantity=1)])
    body = _page(login(player), club, result)
    strip = body.split("data-next-todo")[1]
    assert "Next on your list" in strip
    assert "quest" in strip.lower()
    assert "ready for the next session" not in strip


def test_header_back_link_goes_to_downtime(login, club, player, result):
    body = _page(login(player), club, result)
    head = body.split("wm-back-link")[1].split("</a>")[0]
    assert "Back to Downtime" in head
    assert url("play", club) in head
    assert "Back to Town" not in body


def test_fragment_shows_strip_and_spin_does_not(login, club, player, result):
    c = login(player)
    frag = c.get(url("result", club, result.pk) + "?fragment=body", HTTP_HX_REQUEST="true")
    assert b"data-next-todo" in frag.content
    assert b"Start another action" in frag.content
    spin = _page(c, club, result, "?spin=1")
    assert "data-next-todo" not in spin
    assert "Start another action" not in spin


def test_gm_viewing_player_result_sees_no_strip(login, club, game_master, result):
    body = _page(login(game_master), club, result)
    assert "data-next-todo" not in body
    assert "Start another action" not in body


def test_quest_banner_keeps_text_and_shows_strip(login, club, player, character):
    c = login(player)
    session = c.session
    session["quest_celebration"] = {
        "club": club.slug,
        "quest": "Rope job",
        "character": character.name,
        "rows": [{"symbol": "x", "label": "10 gp"}],
    }
    session.save()
    body = c.get(reverse("quests:index", args=[club.slug])).content.decode()
    assert "Quest complete: Rope job" in body
    assert "Next on your list" in body.split("Quest complete: Rope job")[1]


def test_dashboard_spend_modal_renders(login, club, player, character, action, entries):
    services.award(character, 3)
    r = login(player).post(
        reverse("accounts:dashboard_downtime_spend", args=[club.slug, action.pk]),
        HTTP_HX_REQUEST="true",
    )
    assert r.status_code == 200
