import pytest
from django.contrib.messages import get_messages
from django.template.loader import render_to_string
from django.test import RequestFactory
from django.urls import reverse

from downtime import services as downtime
from goals.models import ClubGoal, GoalGift
from goals.views.give import give_context
from ledger.services import LedgerService, Line

pytestmark = [pytest.mark.django_db, pytest.mark.story("U541")]

WARNING = "What you give is spent. It cannot be taken back or moved to another character."


@pytest.fixture
def rich(character, item, player, membership_of):
    LedgerService().record(character, "award", [Line(coins=1000), Line(item, 5)], actor=player)
    downtime.award(character, 10, kind="award")
    return character


@pytest.fixture
def membership_of(club):
    from accounts.models import Membership

    return lambda user: Membership.objects.get(user=user, club=club)


@pytest.fixture
def goal(club, item, make_goal):
    return make_goal(club, coins=500, points=4, items={item: 3})


def url(goal):
    return reverse("goals:give", args=[goal.club.slug, goal.pk])


def flashes(response):
    return [str(m) for m in get_messages(response.wsgi_request)]


def post(login, user, goal, character, **data):
    return login(user).post(url(goal), {"character": character.pk, **data})


def test_owner_gives_and_is_redirected(login, player, goal, rich, item):
    r = post(login, player, goal, rich, coins_gp="2", coins_2="0", points="3")
    assert r.status_code == 302
    assert r["Location"] == reverse("goals:detail", args=[goal.club.slug, goal.pk])
    gift = GoalGift.objects.get()
    assert (gift.coins, gift.points) == (200, 3)
    assert flashes(r) == ["Aria gave 2 gp and 3 downtime points to Rebuild the bridge."]


def test_item_gift_names_the_item(login, player, goal, rich, item):
    r = post(login, player, goal, rich, **{f"item_{item.pk}": "2"})
    assert flashes(r) == ["Aria gave 2 Rope to Rebuild the bridge."]


def test_capped_gift_says_what_was_capped(login, player, goal, rich, make_gift):
    make_gift(goal, rich, coins=300)
    r = post(login, player, goal, rich, coins_gp="5")
    assert flashes(r) == [
        "Aria gave 2 gp to Rebuild the bridge. "
        "The goal needed only 2 gp, so the rest stayed with Aria."
    ]


@pytest.mark.story("U542")
def test_finishing_gift_says_so(login, player, goal, rich, item):
    ClubGoal.objects.filter(pk=goal.pk).update(coins_needed=100, points_needed=0)
    goal.item_needs.all().delete()
    r = post(login, player, goal, rich, coins_gp="1")
    assert "That gift finished the goal." in flashes(r)[0]
    goal.refresh_from_db()
    assert goal.status == "finished"


def test_get_is_not_allowed(login, player, goal):
    assert login(player).get(url(goal)).status_code == 405


def test_another_clubs_goal_is_404(login, player, other_club, make_goal, rich):
    other = make_goal(other_club, coins=10)
    r = login(player).post(
        reverse("goals:give", args=[other_club.slug, other.pk]), {"character": rich.pk}
    )
    assert r.status_code == 404
    r = login(player).post(reverse("goals:give", args=["club-a", other.pk]), {"character": rich.pk})
    assert r.status_code == 404


def test_feature_off_is_404(login, player, goal, rich, club, club_features_off):
    club_features_off(club, "goals")
    assert post(login, player, goal, rich, coins_gp="1").status_code == 404
    assert GoalGift.objects.count() == 0


def test_mismatched_character_writes_nothing(login, player, goal, rich, club, other_player):
    r = login(player).post(url(goal), {"character": rich.pk + 99, "coins_gp": "1"})
    assert r.status_code == 302
    assert "selected character changed" in flashes(r)[0]
    assert GoalGift.objects.count() == 0


def test_no_character_flashes_an_error(login, other_player, goal):
    r = login(other_player).post(url(goal), {"character": 1, "coins_gp": "1"})
    assert flashes(r) == ["Choose a character before you give."]


def test_short_balance_flashes_an_error(login, player, goal, rich):
    ClubGoal.objects.filter(pk=goal.pk).update(coins_needed=5000)
    r = post(login, player, goal, rich, coins_gp="20")
    assert r.status_code == 302
    assert GoalGift.objects.count() == 0
    assert flashes(r)


def test_closed_goal_flashes_an_error(login, player, goal, rich):
    ClubGoal.objects.filter(pk=goal.pk).update(status="closed")
    r = post(login, player, goal, rich, coins_gp="1")
    assert "closed" in flashes(r)[0]
    assert GoalGift.objects.count() == 0


def _card(goal, user, club):
    request = RequestFactory().get("/")
    request.user = user
    request.club = club
    from accounts.models import Membership

    request.membership = Membership.objects.get(user=user, club=club)
    ctx = give_context(request, goal)
    ctx["request"] = request
    return ctx, render_to_string("goals/_give_card.html", ctx, request=request)


def test_card_shows_warning_and_only_needed_fields(goal, rich, item, player, club):
    ctx, html = _card(goal, player, club)
    assert WARNING in html
    assert "Give to this goal" in html
    assert f'name="item_{item.pk}"' in html and 'name="points"' in html
    assert 'name="coins_gp"' in html
    assert "Aria has 10 gp, 5 Rope and 10 downtime points." in html
    assert "You have 10 gp. The goal still needs 5 gp." in html


def test_card_hides_fields_for_things_not_held(goal, character, player, club):
    LedgerService().record(character, "award", [Line(coins=50)], actor=player)
    ctx, html = _card(goal, player, club)
    assert 'name="coins_gp"' not in html or 'name="coins_pp"' in html
    assert 'name="points"' not in html and "item_" not in html


def test_card_downtime_off_note(goal, rich, player, club, club_features_off):
    club_features_off(club, "downtime")
    ctx, html = _card(goal, player, club)
    assert "Downtime is off in this club, so points cannot be given now." in html
    assert 'name="points"' not in html


def test_finished_goal_renders_nothing(goal, rich, player, club):
    ClubGoal.objects.filter(pk=goal.pk).update(status="finished")
    goal.refresh_from_db()
    ctx, html = _card(goal, player, club)
    assert html.strip() == ""


def test_no_character_shows_the_reason(goal, other_player, club):
    ctx, html = _card(goal, other_player, club)
    assert "You need a character in this club to give." in html
    assert "<form" not in html


def test_nothing_to_give_shows_the_reason(goal, character, player, club):
    ctx, html = _card(goal, player, club)
    assert "Aria has nothing this goal still needs." in html


HX = {"HTTP_HX_REQUEST": "true"}


def hx_post(login, user, goal, character, **data):
    return login(user).post(url(goal), {"character": character.pk, **data}, **HX)


@pytest.mark.story("U969")
def test_htmx_give_answers_with_card_and_progress(login, player, goal, rich):
    r = hx_post(login, player, goal, rich, coins_gp="2", coins_2="0")
    html = r.content.decode()
    assert r.status_code == 200
    assert 'id="goal-give"' in html
    assert 'id="goal-progress"' in html and 'hx-swap-oob="true"' in html
    assert 'id="goal-badge"' in html
    assert 'data-goal-from="0"' in html and 'data-goal-to="40"' in html
    assert "Aria gave 2 gp to Rebuild the bridge." in r["HX-Trigger"]
    assert GoalGift.objects.get().coins == 200


@pytest.mark.story("U969")
def test_htmx_error_returns_card_with_400(login, player, goal, rich):
    ClubGoal.objects.filter(pk=goal.pk).update(coins_needed=5000)
    r = hx_post(login, player, goal, rich, coins_gp="20")
    html = r.content.decode()
    assert r.status_code == 400
    assert 'id="goal-give"' in html and "goal-give-error" in html
    assert "HX-Trigger" not in r
    assert GoalGift.objects.count() == 0


@pytest.mark.story("U969")
def test_htmx_finishing_gift_shows_met_bars(login, player, goal, rich, item):
    ClubGoal.objects.filter(pk=goal.pk).update(coins_needed=100, points_needed=0)
    from goals.models import GoalItemNeed

    GoalItemNeed.objects.filter(goal=goal).delete()
    r = hx_post(login, player, goal, rich, coins_gp="1")
    html = r.content.decode()
    assert r.status_code == 200
    assert "This goal is finished" in html
    assert "wm-goal-bar--met" in html and 'data-goal-to="100"' in html


@pytest.mark.story("U1287")
def test_goal_progress_coin_line_is_plain_text(login, player, goal, rich):
    r = hx_post(login, player, goal, rich, coins_gp="2", coins_2="0")
    html = r.content.decode()
    line = html.split('class="wm-goal-need-count"')[1].split("</span></span>", 1)[0]
    assert "wm-coin-unit" not in line
    assert "gold pieces" not in line
