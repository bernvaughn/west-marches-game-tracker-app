import pytest
from django.urls import reverse

from accounts.features import set_feature
from accounts.features_open_work import open_work_counts
from goals.models import ClubGoal
from items.models import Item
from shops.models import Shop

pytestmark = [pytest.mark.django_db, pytest.mark.story("U540")]


@pytest.fixture
def rope(club):
    return Item.objects.create(club=club, name="Rope", value_cp=100)


@pytest.fixture
def nails(club):
    return Item.objects.create(club=club, name="Nails", value_cp=5)


def _post(items=(), *, name="Rebuild the bridge", gp="", points="", **extra):
    data = {
        "name": name,
        "description": "A bridge.",
        "building": "guild_hall",
        "street_position": "",
        "coins_needed_pp": "",
        "coins_needed_gp": gp,
        "coins_needed_sp": "",
        "coins_needed_cp": "",
        "points_needed": points,
        "item-TOTAL_FORMS": 10,
        "item-INITIAL_FORMS": 0,
        "item-MIN_NUM_FORMS": 0,
        "item-MAX_NUM_FORMS": 10,
    }
    for i, (item, quantity) in enumerate(items):
        data[f"item-{i}-item"] = item.pk
        data[f"item-{i}-quantity"] = quantity
    data.update(extra)
    return data


def _create_url(club):
    return reverse("goals:create", args=[club.slug])


def _edit_url(club, goal):
    return reverse("goals:edit", args=[club.slug, goal.pk])


def _close_url(club, goal):
    return reverse("goals:close", args=[club.slug, goal.pk])


def test_gm_creates_a_goal_with_the_first_free_position(club, game_master, login, rope, nails):
    Shop.objects.create(club=club, name="A", street_position=0)
    Shop.objects.create(club=club, name="B", street_position=1)
    data = _post([(rope, 2), (nails, 30)], gp="5", points="3")
    response = login(game_master).post(_create_url(club), data)
    assert response.status_code == 302
    goal = ClubGoal.objects.get()
    assert goal.coins_needed == 500
    assert goal.points_needed == 3
    assert goal.street_position == 2
    assert goal.created_by == game_master
    assert {n.item: n.quantity for n in goal.item_needs.all()} == {rope: 2, nails: 30}
    assert response.url == reverse("goals:detail", args=[club.slug, goal.pk])


def test_club_admin_creates_a_goal(club, club_admin, login):
    response = login(club_admin).post(_create_url(club), _post(points="1"))
    assert response.status_code == 302
    assert ClubGoal.objects.get().points_needed == 1


def test_create_form_renders(club, game_master, login):
    response = login(game_master).get(_create_url(club))
    assert response.status_code == 200
    assert "What it needs" in response.content.decode()
    assert response.context["form"]["street_position"].value() is None


def test_edit_form_renders_street_position(club, game_master, login, make_goal):
    goal = make_goal(club, points=1, street_position=7)
    response = login(game_master).get(_edit_url(club, goal))
    assert response.status_code == 200
    assert response.context["form"]["street_position"].value() == 7


def _assert_error(client, club, data, text):
    response = client.post(_create_url(club), data)
    assert response.status_code == 200
    assert text in response.content.decode()
    assert not ClubGoal.objects.exists()


def test_no_need_is_an_error(club, game_master, login):
    _assert_error(login(game_master), club, _post(), "Set at least one need")


def test_duplicate_item_is_an_error(club, game_master, login, rope):
    data = _post([(rope, 1), (rope, 2)])
    _assert_error(login(game_master), club, data, "Each item can appear only once.")


def test_item_of_another_club_is_an_error(club, other_club, game_master, login):
    foreign = Item.objects.create(club=other_club, name="Foreign", value_cp=1)
    _assert_error(login(game_master), club, _post([(foreign, 1)]), "valid choice")


def test_quantity_below_one_is_an_error(club, game_master, login, rope):
    _assert_error(login(game_master), club, _post([(rope, 0)]), "greater than or equal to 1")


def test_edit_before_a_gift_changes_needs(club, game_master, login, make_goal, rope, nails):
    goal = make_goal(club, coins=100, items={rope: 1})
    need = goal.item_needs.get()
    data = _post(
        [(nails, 4)],
        gp="2",
        **{
            "item-INITIAL_FORMS": 1,
            "item-0-id": need.pk,
            "item-0-goal": goal.pk,
            "item-0-item": rope.pk,
            "item-0-quantity": 6,
            "item-1-item": nails.pk,
            "item-1-quantity": 4,
        },
    )
    data.pop("item-0-DELETE", None)
    response = login(game_master).post(_edit_url(club, goal), data)
    assert response.status_code == 302
    goal.refresh_from_db()
    assert goal.coins_needed == 200
    assert {n.item: n.quantity for n in goal.item_needs.all()} == {rope: 6, nails: 4}


def test_edit_after_a_gift_keeps_needs(
    club, game_master, login, make_goal, make_gift, character, rope
):
    goal = make_goal(club, coins=100, points=2, items={rope: 1})
    make_gift(goal, character, points=1)
    url = _edit_url(club, goal)
    page = login(game_master).get(url)
    assert "Needs are locked after the first gift." in page.content.decode()
    data = _post([(rope, 9)], name="Better bridge", gp="50", points="9")
    assert login(game_master).post(url, data).status_code == 302
    goal.refresh_from_db()
    assert goal.name == "Better bridge"
    assert goal.coins_needed == 100
    assert goal.points_needed == 2
    assert goal.item_needs.get().quantity == 1


def test_edit_with_blank_position_keeps_it(club, game_master, login, make_goal):
    goal = make_goal(club, points=1, street_position=7)
    response = login(game_master).post(_edit_url(club, goal), _post(points="1"))
    assert response.status_code == 302
    goal.refresh_from_db()
    assert goal.street_position == 7


def test_close_confirm_and_post(club, game_master, login, make_goal):
    goal = make_goal(club, points=1)
    client = login(game_master)
    assert "Gifts stay spent" in client.get(_close_url(club, goal)).content.decode()
    assert client.post(_close_url(club, goal)).status_code == 302
    goal.refresh_from_db()
    assert goal.status == "closed"
    assert goal.closed_at is not None


def test_close_leaves_a_finished_goal_alone(club, game_master, login, make_goal):
    goal = make_goal(club, points=1, status="finished")
    assert login(game_master).post(_close_url(club, goal)).status_code == 302
    goal.refresh_from_db()
    assert goal.status == "finished"
    assert goal.closed_at is None


@pytest.mark.parametrize("name", ["create", "edit", "close"])
def test_player_gets_403(club, player, login, make_goal, name):
    goal = make_goal(club, points=1)
    url = {"create": _create_url, "edit": _edit_url, "close": _close_url}[name]
    url = url(club) if name == "create" else url(club, goal)
    client = login(player)
    assert client.get(url).status_code == 403
    assert client.post(url).status_code == 403


@pytest.mark.parametrize("name", ["edit", "close"])
def test_other_club_goal_gives_404(club, other_club, game_master, login, make_goal, name):
    goal = make_goal(other_club, points=1)
    url = {"edit": _edit_url, "close": _close_url}[name](club, goal)
    assert login(game_master).get(url).status_code == 404


@pytest.mark.story("A92")
def test_feature_off_shows_the_off_page(club, game_master, login):
    set_feature(club, "goals", False)
    response = login(game_master).get(_create_url(club))
    assert not ClubGoal.objects.exists()
    assert response.status_code != 200 or "What it needs" not in response.content.decode()


@pytest.mark.story("A92")
def test_open_work_counts_only_open_goals(club, other_club, make_goal):
    make_goal(club, points=1)
    make_goal(club, name="Two", points=1)
    make_goal(club, name="Done", points=1, status="finished")
    make_goal(club, name="Shut", points=1, status="closed")
    make_goal(other_club, points=1)
    assert open_work_counts(club, "goals") == [("Open goals", 2)]
