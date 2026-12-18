import pytest
from django.urls import reverse

from accounts.models import Message
from ledger.models import LedgerEntry
from rewards.models import RewardGrant

pytestmark = [pytest.mark.story("U705"), pytest.mark.django_db]


@pytest.fixture
def url(club, reward_request):
    return reverse("rewards:grant", args=[club.slug, reward_request.pk])


def post_data(item, **extra):
    data = {
        "coins_pp": "0",
        "coins_gp": "0",
        "coins_sp": "0",
        "coins_cp": "500",
        "xp": "300",
        "note": "Rewards from Goblin cave",
        "date": "2026-01-02",
        "items-TOTAL_FORMS": "2",
        "items-INITIAL_FORMS": "0",
        "items-MIN_NUM_FORMS": "0",
        "items-MAX_NUM_FORMS": "22",
        "items-0-item": str(item.pk),
        "items-0-quantity": "2",
        "items-1-item": "",
        "items-1-quantity": "",
        "once_token": "tok-1",
    }
    data.update(extra)
    return data


def test_get_is_prefilled(login, game_master, url, item):
    response = login(game_master).get(url)
    assert response.status_code == 200
    form = response.context["form"]
    assert form.initial["coins"] == 500
    assert form.initial["note"] == "Rewards from Goblin cave"
    assert response.context["formset"].initial == [{"item": item.pk, "quantity": 2}]
    html = response.content.decode()
    assert "Silver locket" in html
    assert 'name="items-0-item"' in html
    assert "Silver locket" not in str(response.context["formset"].initial)


def test_post_grants_once(login, game_master, url, item, character, reward_request):
    client = login(game_master)
    response = client.post(url, post_data(item))
    assert response.status_code == 302, response.context["form"].errors
    assert LedgerEntry.objects.get(kind="award").lines.filter(coins=500).exists()
    assert RewardGrant.objects.count() == 1
    client.post(url, post_data(item))
    assert RewardGrant.objects.count() == 1
    assert LedgerEntry.objects.filter(kind="award").count() == 1


def test_empty_post_shows_error(login, game_master, url, item):
    data = post_data(item, coins_cp="0", xp="", **{"items-0-item": "", "items-0-quantity": ""})
    response = login(game_master).post(url, data)
    assert response.status_code == 200
    assert "Give at least one thing" in response.content.decode()


def test_player_is_refused(login, player, url):
    assert login(player).get(url).status_code in (302, 403, 404)


def test_other_club_request_is_404(login, game_master, club, reward_request):
    from accounts.models import Club

    other = Club.objects.create(name="Other", slug="other")
    url = reverse("rewards:grant", args=[other.slug, reward_request.pk])
    assert login(game_master).get(url).status_code in (403, 404)


def test_handled_sheet_and_undo(login, game_master, club, reward_grant, reward_request, character):
    type(character).objects.filter(pk=character.pk).update(xp=300)
    client = login(game_master)
    sheet = reverse("rewards:grant", args=[club.slug, reward_request.pk])
    assert "Undo this grant" in client.get(sheet).content.decode()
    response = client.post(
        reverse("rewards:grant_undo", args=[club.slug, reward_grant.pk]), {"once_token": "u1"}
    )
    assert response.status_code == 302
    reward_request.message.refresh_from_db()
    assert reward_request.message.status == Message.Status.OPEN


def test_inbox_lists_kind(login, game_master, club, reward_request):
    client = login(game_master)
    inbox = reverse("accounts:message_inbox", args=[club.slug])
    html = client.get(inbox + "?status=open&kind=reward_request").content.decode()
    assert "Rewards earned in play" in html
    assert "Reward requests" in html
    assert reverse("rewards:grant", args=[club.slug, reward_request.pk]) in html
    assert reverse("rewards:decline", args=[club.slug, reward_request.pk]) in html
    assert "Give coins" not in html


def test_review_inbox_source(rf, game_master, club, reward_request):
    from accounts.inbox_source import SOURCE
    from accounts.models import Membership

    request = rf.get("/")
    request.club = club
    request.user = game_master
    request.membership = Membership.objects.get(user=game_master, club=club)
    (item,) = [i for i in SOURCE.items(request) if i.item_key == str(reward_request.message_id)]
    assert item.quick_approve is False
    assert item.open_url == reverse("rewards:grant", args=[club.slug, reward_request.pk])
