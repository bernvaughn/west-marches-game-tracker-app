from datetime import date

import pytest
from django.urls import reverse

from achievements import services as achievement_services
from ledger.models import LedgerEntry
from ledger.services import Line
from play_sessions.models import SessionWrapup
from player_items.models import PlayerNotice
from rewards import notices
from rewards.grant import grant_request
from rewards.views_rewards import moment_kind

pytestmark = [pytest.mark.story("U976"), pytest.mark.django_db]


def moment_url(club, notice):
    return reverse("rewards:reward_moment", args=[club.slug, notice.pk])


def grant(reward_request, game_master, **over):
    args = {
        "lines": [Line(item=reward_request.lines.first().item, quantity=2)],
        "coins": 500,
        "xp": 300,
        "points": 0,
        "note": "Rewards",
        "date": date(2026, 1, 2),
    }
    args.update(over)
    return grant_request(reward_request, by=game_master, **args)


def test_granted_notice_shows_cards(login, player, club, reward_request, game_master):
    grant(reward_request, game_master)
    notice = PlayerNotice.objects.get()
    client = login(player)
    response = client.get(moment_url(club, notice), HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    body = response.content.decode()
    assert "Rope" in body and "x2" in body
    assert "data-wm-coins" in body
    assert "XP" in body and "x300" in body
    assert "data-fanfare" in body
    dashboard = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert "See reward" in dashboard.content.decode()


def test_plain_get_is_a_full_page(login, player, club, reward_request, game_master):
    grant(reward_request, game_master)
    notice = PlayerNotice.objects.get()
    response = login(player).get(moment_url(club, notice))
    body = response.content.decode()
    assert "<html" in body and "Rope" in body and "reward_reveal" in body


def test_wrapup_grant_shows_request_items(
    login, player, club, reward_request, game_master, played_session
):
    wrapup = SessionWrapup.objects.create(session=played_session, created_by=game_master)
    from rewards.wrapup import mark_handled

    mark_handled([reward_request.pk], wrapup, game_master)
    notice = PlayerNotice.objects.get()
    body = login(player).get(moment_url(club, notice), HTTP_HX_REQUEST="true").content.decode()
    assert "Rope" in body and "data-wm-coins" in body


def test_achievement_notices_show_title(login, player, club, character, game_master):
    from accounts.models import Membership

    game_membership = Membership.objects.get(user=game_master, club=club)
    achievement_services.give(character, "Goblin slayer", "Beat the goblins", game_membership)
    notice = PlayerNotice.objects.get()
    assert moment_kind(notice) == "achievement"
    body = login(player).get(moment_url(club, notice), HTTP_HX_REQUEST="true").content.decode()
    assert "Goblin slayer" in body and "🏆" in body


def test_declined_notice_has_no_moment(login, player, club, declined_request):
    notice = PlayerNotice.objects.create(
        membership=declined_request.message.sender,
        club=club,
        character=declined_request.character,
        kind="generic",
        text=notices.declined_text(declined_request, "No"),
    )
    assert moment_kind(notice) is None
    assert login(player).get(moment_url(club, notice)).status_code == 404


def test_undone_legacy_grant_falls_back_to_text(login, player, club, reward_request, game_master):
    from rewards.grant import undo_grant

    grant_obj = grant(reward_request, game_master)
    # Grants from before the notice link have no safe way to identify their notice.
    grant_obj.notice = None
    grant_obj.save(update_fields=["notice"])
    undo_grant(grant_obj, game_master)
    notice = PlayerNotice.objects.get()
    body = login(player).get(moment_url(club, notice), HTTP_HX_REQUEST="true").content.decode()
    assert body.count("wm-reward-card__name") == 1 and "x2" not in body


def test_access_is_limited(
    login, player, other_player, club, other_club, reward_request, game_master, client
):
    grant(reward_request, game_master)
    notice = PlayerNotice.objects.get()
    url = moment_url(club, notice)
    assert login(other_player).get(url).status_code == 404
    assert login(player).post(url).status_code == 405
    assert client.get(url).status_code in (302, 403, 404)


def test_opening_changes_nothing(login, player, club, reward_request, game_master):
    grant(reward_request, game_master)
    notice = PlayerNotice.objects.get()
    client = login(player)
    entries = LedgerEntry.objects.count()
    for _ in range(2):
        assert client.get(moment_url(club, notice)).status_code == 200
    notice.refresh_from_db()
    assert notice.dismissed_at is None
    assert PlayerNotice.objects.count() == 1
    assert LedgerEntry.objects.count() == entries


def test_moment_kind_matches_notice_text(reward_request, character):
    def make(text):
        return PlayerNotice(
            membership=character.owner, club=character.club, character=character, text=text
        )

    assert moment_kind(make(notices.granted_text(reward_request))) == "award"
    assert moment_kind(make(notices.changed_text(reward_request, ["Rope"]))) == "award"
    assert moment_kind(make(notices.changed_text(reward_request, []))) is None


def test_moment_kind_knows_several_achievements(character):
    text = "Aria earned 2 achievements: A and B."
    notice = PlayerNotice(
        membership=character.owner, club=character.club, character=character, text=text
    )
    assert moment_kind(notice) == "achievement"


@pytest.mark.story("U988")
@pytest.mark.parametrize("who", ["A GM", "A game master"])
def test_moment_kind_accepts_old_and_new_gm_achievement_text(character, who):
    text = f"{who} gave Aria an achievement: Brave."
    notice = PlayerNotice(
        membership=character.owner, club=character.club, character=character, text=text
    )
    assert moment_kind(notice) == "achievement"
