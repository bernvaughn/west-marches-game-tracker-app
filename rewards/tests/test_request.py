import pytest
from django.urls import reverse

from accounts.dashboard_providers import MessagesDashboardProvider
from accounts.models import Message
from downtime.models import DowntimePointEntry
from ledger.models import LedgerEntry
from rewards.models import RewardRequest
from rewards.services import create_request

pytestmark = [pytest.mark.story("U701"), pytest.mark.django_db]


@pytest.fixture
def url(club, character):
    return reverse("rewards:request_new", kwargs={"club_slug": club.slug, "pk": character.pk})


def base_post(played_session, **extra):
    data = {
        "session": str(played_session.pk),
        "source": "Goblin cave",
        "line-TOTAL_FORMS": "20",
        "line-INITIAL_FORMS": "0",
        "line-MIN_NUM_FORMS": "0",
        "line-MAX_NUM_FORMS": "20",
    }
    data.update(extra)
    return data


def test_get_lists_played_sessions_and_before(login, player, url, played_session):
    response = login(player).get(url)
    assert response.status_code == 200
    html = response.content.decode()
    assert "Goblin cave" in html
    assert "Before joining the app" in html
    assert response.context["form"].initial["session"] == str(played_session.pk)


def test_get_preselects(login, player, url, played_session):
    c = login(player)
    assert c.get(url + "?session=before").context["form"].initial["session"] == "before"
    assert c.get(url + "?reward=xp").context["form"].initial["ask_xp"] is True
    assert "ask_loot" not in c.get(url + "?reward=bogus").context["form"].initial


def test_post_writes_request_and_nothing_else(
    login, player, url, club, character, played_session, item
):
    xp_before = character.xp
    data = base_post(
        played_session,
        ask_xp="on",
        xp="300",
        ask_points="on",
        points="2",
        **{
            "coins_0": "0",
            "coins_1": "5",
            "line-0-item": str(item.pk),
            "line-0-quantity": "2",
            "line-1-text": "Silver locket",
            "line-1-quantity": "1",
        },
    )
    response = login(player).post(url, data)
    assert response.status_code == 302
    assert response["Location"] == reverse(
        "rewards:character_rewards", kwargs={"club_slug": club.slug, "pk": character.pk}
    )
    message = Message.objects.get(kind=Message.Kind.REWARD_REQUEST)
    assert message.status == Message.Status.OPEN
    assert item.name in message.body
    assert "Where from: Goblin cave" in message.body
    req = RewardRequest.objects.get()
    assert req.lines.count() == 2
    assert req.session == played_session
    assert req.ask_loot and req.ask_xp and req.xp == 300
    assert not LedgerEntry.objects.exists()
    assert not DowntimePointEntry.objects.exists()
    character.refresh_from_db()
    assert character.xp == xp_before


def test_before_has_no_session_and_blank_xp_is_none(login, player, url, played_session):
    data = base_post(played_session, session="before", ask_xp="on")
    assert login(player).post(url, data).status_code == 302
    req = RewardRequest.objects.get()
    assert req.session is None
    assert req.ask_xp and req.xp is None


@pytest.mark.parametrize(
    "extra",
    [
        {},  # no ask
        {"ask_xp": "on", "source": ""},
        {"line-0-text": "x", "line-0-item": "999999"},
    ],
)
def test_invalid_posts_write_nothing(login, player, url, played_session, extra):
    response = login(player).post(url, base_post(played_session, **extra))
    assert response.status_code == 200
    assert not RewardRequest.objects.exists()


def test_item_and_text_in_one_row_is_refused(login, player, url, played_session, item):
    data = base_post(played_session, **{"line-0-item": str(item.pk), "line-0-text": "x"})
    assert login(player).post(url, data).status_code == 200
    assert not RewardRequest.objects.exists()


def test_session_not_played_is_refused(login, player, url, club, played_session):
    from django.utils import timezone

    from play_sessions.models import PlaySession

    other = PlaySession.objects.create(club=club, title="Other", starts_at=timezone.now())
    data = base_post(played_session, session=str(other.pk), ask_xp="on")
    assert login(player).post(url, data).status_code == 200
    assert not RewardRequest.objects.exists()


def test_too_many_lines_refused(login, player, url, played_session):
    data = base_post(played_session, ask_xp="on")
    data["line-TOTAL_FORMS"] = "21"
    assert login(player).post(url, data).status_code == 200
    assert not RewardRequest.objects.exists()


def test_other_members_get_404(login, game_master, url):
    assert login(game_master).get(url).status_code == 404


@pytest.mark.parametrize("field", ["is_dead", "is_archived"])
def test_dead_or_archived_owner_gets_403(login, player, url, character, field):
    from django.utils import timezone

    from player_characters.models import Character

    if field == "is_dead":
        Character.objects.filter(pk=character.pk).update(died_on=timezone.localdate())
    else:
        Character.objects.filter(pk=character.pk).update(archived_at=timezone.now())
    assert login(player).get(url).status_code == 403


def test_create_request_is_atomic(character, player, played_session):
    with pytest.raises(Exception):  # noqa: B017
        create_request(
            character,
            character.owner,
            played_session,
            lines=[(None, "", 0)],
            coins=0,
            ask_xp=False,
            xp=None,
            ask_points=False,
            points=None,
            ask_loot=True,
            source="x",
        )
    assert not Message.objects.filter(kind=Message.Kind.REWARD_REQUEST).exists()
    assert not RewardRequest.objects.exists()


def test_sheet_link_for_owner_only(login, player, game_master, club, character):
    sheet = reverse("characters:detail", args=[club.slug, character.pk])
    link = reverse("rewards:request_new", kwargs={"club_slug": club.slug, "pk": character.pk})
    assert link in login(player).get(sheet).content.decode()
    assert link not in login(game_master).get(sheet).content.decode()


def test_message_page_links_to_form(login, player, club, character):
    html = login(player).get(reverse("accounts:message_new", args=[club.slug])).content.decode()
    assert "?reward=loot" in html


def test_dashboard_item(rf, player, club, character):
    request = rf.get("/")
    request.user = player
    ctx = MessagesDashboardProvider().get_context(request, club, character, None)
    assert any(i["label"] == "Ask for missing rewards" for i in ctx["message_items"])
