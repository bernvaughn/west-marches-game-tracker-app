import pytest
from django.urls import reverse

from accounts.models import User
from downtime.models import DowntimeAction
from quests.models import Quest
from sandbox.models import DemoSandbox
from shops.models import Shop

pytestmark = pytest.mark.django_db

HX = {"HTTP_HX_REQUEST": "true"}
SENTENCE = "See the plans"


def _owner(club, plan="free"):
    owner = User.objects.create_user(f"owner-{plan}@example.com", password="pw", plan=plan)
    club.owner = owner
    club.save()
    return owner


def _fill(club, shops=0, actions=0, quests=0):
    Shop.objects.bulk_create([Shop(club=club, name=f"s{i}") for i in range(shops)])
    DowntimeAction.objects.bulk_create(
        [DowntimeAction(club=club, name=f"a{i}") for i in range(actions)]
    )
    Quest.objects.bulk_create([Quest(club=club, name=f"q{i}") for i in range(quests)])


def _town(club):
    return (
        Shop.objects.filter(club=club).count()
        + DowntimeAction.objects.filter(club=club).count()
        + Quest.objects.filter(club=club).count()
    )


def _u(app, name, club, *args):
    return reverse(f"{app}:{name}", args=[club.slug, *args])


def _shop_post():
    return {
        "name": "Lantern",
        "description": "",
        "keeper_name": "",
        "keeper_description": "",
        "color": "parchment",
        "silhouette": "hooded_trader",
        "symbol": "",
        "sell_percent": "100",
        "buy_percent": "50",
    }


def _action_post():
    return {
        "name": "Fishing",
        "description": "",
        "cost": "1",
        "start_date": "",
        "end_date": "",
        "entries-TOTAL_FORMS": "0",
        "entries-INITIAL_FORMS": "0",
        "entries-MIN_NUM_FORMS": "0",
        "entries-MAX_NUM_FORMS": "1000",
    }


def _agenda_post():
    return {
        "name": "Fish",
        "description": "",
        "cost": 1,
        "start_date": "2030-03-04",
        "end_date": "2030-03-08",
    }


def _quest_post(item):
    return {
        "name": "New quest",
        "description": "d",
        "req-TOTAL_FORMS": 1,
        "req-INITIAL_FORMS": 0,
        "req-0-item": item.pk,
        "req-0-quantity": 1,
        "rew-TOTAL_FORMS": 1,
        "rew-INITIAL_FORMS": 0,
        "rew-0-item": "",
        "rew-0-quantity": 0,
        "rew-0-coins_cp": 5,
    }


KINDS = {
    "shop": ("shops", "manage_create", _shop_post, {}),
    "action": ("downtime", "action_new", _action_post, {}),
    "agenda": ("downtime", "agenda_action_create", _agenda_post, {}),
    "agenda_htmx": ("downtime", "agenda_action_create", _agenda_post, HX),
}


@pytest.mark.story("U379")
@pytest.mark.parametrize("kind", list(KINDS))
def test_free_club_allows_30th_and_refuses_31st(kind, club_admin_client, club):
    app, name, data, extra = KINDS[kind]
    _owner(club)
    _fill(club, shops=29)
    assert club_admin_client.post(_u(app, name, club), data(), **extra).status_code in (
        200,
        204,
        302,
    )
    assert _town(club) == 30
    r = club_admin_client.post(_u(app, name, club), data(), **extra)
    assert r.status_code == 200
    assert _town(club) == 30
    assert SENTENCE in r.content.decode()
    assert reverse("plans") in r.content.decode()


@pytest.mark.story("U379")
def test_quest_limit_on_plus_club(club_admin_client, club, item):
    _owner(club, "plus")
    _fill(club, quests=299)
    url = _u("quests", "create", club)
    assert club_admin_client.post(url, _quest_post(item)).status_code == 302
    assert _town(club) == 300
    r = club_admin_client.post(url, _quest_post(item))
    assert r.status_code == 200
    assert _town(club) == 300
    assert SENTENCE in r.content.decode()


@pytest.mark.story("U379")
def test_mixed_counts_add_up(club_admin_client, club):
    _owner(club)
    _fill(club, shops=10, actions=19)
    url = _u("shops", "manage_create", club)
    assert club_admin_client.post(url, _shop_post()).status_code == 302
    r = club_admin_client.post(url, _shop_post())
    assert r.status_code == 200
    assert _town(club) == 30


@pytest.mark.story("U379")
def test_full_club_get_shows_notice_and_form(club_admin_client, club):
    _owner(club)
    _fill(club, shops=10, actions=20)
    for app, name in [("shops", "manage_create"), ("downtime", "action_new")]:
        html = club_admin_client.get(_u(app, name, club)).content.decode()
        assert SENTENCE in html
        assert "<form" in html


@pytest.mark.story("U380")
def test_over_limit_club_can_still_edit(club_admin_client, club):
    _owner(club)
    _fill(club, shops=20, actions=15)
    shop = Shop.objects.filter(club=club).first()
    action = DowntimeAction.objects.filter(club=club).first()
    assert club_admin_client.get(_u("shops", "manage_edit", club, shop.pk)).status_code == 200
    data = _shop_post() | {"name": "Renamed"}
    assert (
        club_admin_client.post(_u("shops", "manage_edit", club, shop.pk), data).status_code == 302
    )
    assert club_admin_client.get(_u("downtime", "action_edit", club, action.pk)).status_code == 200
    data = _action_post() | {"name": "Renamed"}
    assert (
        club_admin_client.post(_u("downtime", "action_edit", club, action.pk), data).status_code
        == 302
    )
    assert _town(club) == 35
    assert Shop.objects.get(pk=shop.pk).name == "Renamed"


@pytest.mark.story("U390")
def test_sandbox_and_ownerless_clubs_have_no_limit(club_admin_client, club, club_admin):
    _fill(club, shops=30)
    url = _u("shops", "manage_create", club)
    assert club_admin_client.post(url, _shop_post()).status_code == 302
    _owner(club)
    DemoSandbox.objects.create(slot=1, club=club, visitor=club_admin)
    assert club_admin_client.post(url, _shop_post()).status_code == 302
    assert _town(club) == 32
