"""Tests for the stats foundation (U174)."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, User
from items.models import Item
from items.services import StackedPricingService
from ledger.models import LedgerEntry, LedgerLine
from player_characters.models import Character
from player_characters.stats import (
    cards_for,
    discover,
    request_viewer,
)
from player_characters.stats.data import (
    coin_balances,
    counted_characters,
    downtime_balances,
    item_holdings,
    item_values,
    stats_cache,
)
from player_characters.stats.ranking import top_n

pytestmark = [pytest.mark.story("U174"), pytest.mark.django_db]


# ---------------------------------------------------------------------------
# counted_characters
# ---------------------------------------------------------------------------
def test_counted_characters_alive_unarchived_in(club, player, character):
    assert character in counted_characters(club)


def test_counted_characters_dead_out(club, player):
    owner = Membership.objects.get(user=player, club=club)
    dead = Character.objects.create(
        club=club, owner=owner, name="Dead Char", died_on=timezone.localdate()
    )
    assert dead not in counted_characters(club)


def test_counted_characters_archived_out(club, player):
    owner = Membership.objects.get(user=player, club=club)
    archived = Character.objects.create(
        club=club, owner=owner, name="Archived Char", archived_at=timezone.now()
    )
    assert archived not in counted_characters(club)


def test_counted_characters_dead_and_archived_out(club, player):
    owner = Membership.objects.get(user=player, club=club)
    dead_archived = Character.objects.create(
        club=club,
        owner=owner,
        name="Dead Archived",
        died_on=timezone.localdate(),
        archived_at=timezone.now(),
    )
    assert dead_archived not in counted_characters(club)


def test_counted_characters_other_club_out(other_club, club, player):
    Membership.objects.get(user=player, club=club)
    other_owner = Membership.objects.create(
        user=User.objects.create_user("other2@example.com", password="pw", display_name="Other2"),
        club=other_club,
    )
    other_char = Character.objects.create(
        club=other_club, owner=other_owner, name="Other Club Char"
    )
    assert other_char not in counted_characters(club)


def test_counted_characters_gm_owned_in(club, game_master):
    gm_owner = Membership.objects.get(user=game_master, club=club)
    gm_char = Character.objects.create(club=club, owner=gm_owner, name="GM Char")
    assert gm_char in counted_characters(club)


# ---------------------------------------------------------------------------
# Access control
# ---------------------------------------------------------------------------
def test_access_player_gets_200(client, club, player, login):
    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))
    assert resp.status_code == 200


def test_access_gm_gets_200(client, club, game_master, login):
    client = login(game_master)
    resp = client.get(reverse("characters:stats", args=[club.slug]))
    assert resp.status_code == 200


def test_access_club_admin_gets_200(client, club, club_admin, login):
    client = login(club_admin)
    resp = client.get(reverse("characters:stats", args=[club.slug]))
    assert resp.status_code == 200


def test_access_other_club_user_gets_404(client, other_club, club, player, login):
    """A user who is a member of another club but not this one gets 404 (club hidden)."""
    client = login(player)
    resp = client.get(reverse("characters:stats", args=[other_club.slug]))
    assert resp.status_code == 404


def test_access_anonymous_redirects_to_login(client, club):
    resp = client.get(reverse("characters:stats", args=[club.slug]))
    assert resp.status_code == 302
    assert "/accounts/login/" in resp.url


# ---------------------------------------------------------------------------
# top_n ranking
# ---------------------------------------------------------------------------
def test_top_n_simple_order():
    rows = [{"name": "A", "val": 10}, {"name": "B", "val": 20}, {"name": "C", "val": 5}]
    ranked = top_n(rows, key=lambda r: r["val"], n=10)
    assert [r.value for r in ranked] == [20, 10, 5]
    assert [r.rank for r in ranked] == [1, 2, 3]


def test_top_n_ties_share_rank():
    rows = [{"name": "A", "val": 20}, {"name": "B", "val": 20}, {"name": "C", "val": 10}]
    ranked = top_n(rows, key=lambda r: r["val"], n=10)
    assert [r.rank for r in ranked] == [1, 1, 3]


def test_top_n_name_tiebreak_case_insensitive():
    rows = [{"name": "b", "val": 10}, {"name": "A", "val": 10}]
    ranked = top_n(rows, key=lambda r: r["val"], n=10)
    assert ranked[0].row["name"] == "A"
    assert ranked[1].row["name"] == "b"


def test_top_n_tied_tenth_includes_all_tied():
    rows = [{"name": f"C{i}", "val": 10} for i in range(12)]
    ranked = top_n(rows, key=lambda r: r["val"], n=10)
    assert len(ranked) == 12


def test_top_n_no_tie_at_tenth_exactly_ten():
    rows = [{"name": f"C{i}", "val": 20 - i} for i in range(12)]
    ranked = top_n(rows, key=lambda r: r["val"], n=10)
    assert len(ranked) == 10


def test_top_n_fewer_than_n():
    rows = [{"name": "A", "val": 10}, {"name": "B", "val": 5}]
    ranked = top_n(rows, key=lambda r: r["val"], n=10)
    assert len(ranked) == 2


def test_top_n_empty():
    assert top_n([], key=lambda r: r["val"], n=10) == []


def test_top_n_ascending():
    rows = [{"name": "A", "val": 10}, {"name": "B", "val": 5}, {"name": "C", "val": 20}]
    ranked = top_n(rows, key=lambda r: r["val"], n=10, descending=False)
    assert [r.value for r in ranked] == [5, 10, 20]


def test_top_n_zero_values():
    rows = [{"name": "A", "val": 0}, {"name": "B", "val": 0}, {"name": "C", "val": 5}]
    ranked = top_n(rows, key=lambda r: r["val"], n=10)
    assert [r.value for r in ranked] == [5, 0, 0]
    assert [r.rank for r in ranked] == [1, 2, 2]


# ---------------------------------------------------------------------------
# Registry discovery
# ---------------------------------------------------------------------------
def test_registry_discover_includes_private():
    cards = discover(include_private=True)
    keys = {c.key for c in cards}
    assert "example" in keys


def test_registry_discover_excludes_private_by_default():
    cards = discover()
    keys = {c.key for c in cards}
    assert "example" not in keys


def test_registry_ordering_by_position():
    # The example card has position 0, so it should be first when included
    cards = discover(include_private=True)
    assert cards[0].key == "example"


def test_registry_duplicate_key_raises(club, player, rf):
    """cards_for raises ValueError when given cards with duplicate keys."""
    from player_characters.stats import Card

    def build(club, viewer):
        return {}

    card1 = Card(
        key="duplicate",
        title="Card 1",
        blurb="",
        audience="all",
        position=1,
        build=build,
        template="x.html",
    )
    card2 = Card(
        key="duplicate",  # duplicate key
        title="Card 2",
        blurb="",
        audience="all",
        position=2,
        build=build,
        template="x.html",
    )

    request = rf.get("/")
    request.user = player
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    with pytest.raises(ValueError, match="Duplicate card key: duplicate"):
        cards_for(club, viewer, cards=[card1, card2])


# ---------------------------------------------------------------------------
# Viewer
# ---------------------------------------------------------------------------
def test_viewer_player_false_false(player, club, rf):
    request = rf.get("/")
    request.user = player
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)
    assert viewer.sees_amounts is False
    assert viewer.is_staff is False


def test_viewer_gm_true_true(game_master, club, rf):
    request = rf.get("/")
    request.user = game_master
    request.club = club
    request.membership = Membership.objects.get(user=game_master, club=club)
    viewer = request_viewer(request)
    assert viewer.sees_amounts is True
    assert viewer.is_staff is True


def test_viewer_club_admin_true_true(club_admin, club, rf):
    request = rf.get("/")
    request.user = club_admin
    request.club = club
    request.membership = Membership.objects.get(user=club_admin, club=club)
    viewer = request_viewer(request)
    assert viewer.sees_amounts is True
    assert viewer.is_staff is True


def test_viewer_superuser_true_true(site_admin, club, rf):
    request = rf.get("/")
    request.user = site_admin
    request.club = club
    request.membership = None
    viewer = request_viewer(request)
    assert viewer.sees_amounts is True
    assert viewer.is_staff is True


# ---------------------------------------------------------------------------
# Navigation
# ---------------------------------------------------------------------------
def test_nav_entry_in_characters_group(client, club, player, login):
    client = login(player)
    # club_home redirects players to dashboard; nav entries are visible there
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert b"Character stats" in resp.content


def test_nav_entry_url_correct(client, club, player, login):
    client = login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    expected_url = reverse("characters:stats", args=[club.slug])
    assert expected_url.encode() in resp.content


def test_shortcut_order_after_fallen(client, club, player, login):
    # The Fallen left the top bar (U238/U239); Stats stays. The Fallen remains
    # in the side menu, so it is no longer ordered against Stats in the bar.
    client = login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    content = resp.content.decode()
    bar = content[content.index('<nav class="site-header') : content.index("</nav>")]
    assert 'aria-label="The Fallen"' not in bar
    assert 'aria-label="Stats"' in bar
    assert "The Fallen" in content


# ---------------------------------------------------------------------------
# Data helpers query counts
# ---------------------------------------------------------------------------
def test_data_helpers_fixed_query_counts(club, player, django_assert_num_queries, item):
    owner = Membership.objects.get(user=player, club=club)

    # Create 5 characters with ledger lines and items
    chars = []
    for i in range(5):
        c = Character.objects.create(club=club, owner=owner, name=f"Char {i}")
        chars.append(c)
        entry = LedgerEntry.objects.create(
            club=club, character=c, kind=LedgerEntry.Kind.AWARD, note=f"Award {i}"
        )
        LedgerLine.objects.create(entry=entry, coins=1000 * (i + 1))
        LedgerLine.objects.create(entry=entry, item=item, quantity=i + 1)

    # Create 5 more characters (no ledger lines)
    for i in range(5):
        Character.objects.create(club=club, owner=owner, name=f"CharExtra {i}")

    with stats_cache():
        with django_assert_num_queries(1):
            counted_characters(club)
        with django_assert_num_queries(1):
            coin_balances(club)
        with django_assert_num_queries(1):
            item_holdings(club)
        with django_assert_num_queries(1):  # item fetch (item_holdings is cached)
            item_values(club)
        with django_assert_num_queries(1):
            downtime_balances(club)

    # Adding more characters should not change query count
    for i in range(5):
        Character.objects.create(club=club, owner=owner, name=f"CharMore {i}")

    with stats_cache():
        with django_assert_num_queries(1):
            counted_characters(club)
        with django_assert_num_queries(1):
            coin_balances(club)
        with django_assert_num_queries(1):
            item_holdings(club)
        with django_assert_num_queries(1):
            item_values(club)
        with django_assert_num_queries(1):
            downtime_balances(club)


def test_data_helpers_values_correct(club, player, item):
    owner = Membership.objects.get(user=player, club=club)

    # Stacked item
    stacked_item = Item.objects.create(
        club=club,
        name="Stacked Coin",
        is_stacked=True,
        unit_name="coin",
        value_cp=10,
        value_units=1,
    )

    c1 = Character.objects.create(club=club, owner=owner, name="Rich")
    c2 = Character.objects.create(club=club, owner=owner, name="Poor")

    entry1 = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry1, coins=5000)
    LedgerLine.objects.create(entry=entry1, item=item, quantity=10)
    LedgerLine.objects.create(entry=entry1, item=stacked_item, quantity=100)

    entry2 = LedgerEntry.objects.create(club=club, character=c2, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry2, coins=0)
    LedgerLine.objects.create(entry=entry2, item=item, quantity=0)  # zero qty dropped
    LedgerLine.objects.create(entry=entry2, item=stacked_item, quantity=-5)  # negative dropped

    with stats_cache():
        balances = coin_balances(club)
        assert balances[c1.pk] == 5000
        assert balances[c2.pk] == 0  # present with 0

        holdings = item_holdings(club)
        assert holdings[c1.pk][item.pk] == 10
        assert holdings[c1.pk][stacked_item.pk] == 100
        assert c2.pk in holdings
        assert holdings[c2.pk] == {}  # zero/negative dropped

        values = item_values(club)
        # c1: 10 * item.value_cp + sale_price(stacked_item, 100, 100)
        expected_c1 = 10 * item.value_cp + StackedPricingService.sale_price(stacked_item, 100, 100)
        assert values[c1.pk] == expected_c1
        assert values[c2.pk] == 0


def test_data_helpers_cache_works(club, player, django_assert_num_queries):
    owner = Membership.objects.get(user=player, club=club)
    Character.objects.create(club=club, owner=owner, name="Test")

    with stats_cache():
        with django_assert_num_queries(1):
            counted_characters(club)
        with django_assert_num_queries(0):  # cached
            counted_characters(club)

    # Outside cache, runs again
    with django_assert_num_queries(1):
        counted_characters(club)


# ---------------------------------------------------------------------------
# Privacy: staff cards and amounts
# ---------------------------------------------------------------------------
def test_privacy_staff_card_hidden_from_player(club, player, rf):
    from player_characters.stats import Card

    def staff_build(club, viewer):
        return {"secret": "staff only"}

    staff_card = Card(
        key="staff_only",
        title="Staff Card",
        blurb="",
        audience="staff",
        position=10,
        build=staff_build,
        template="x.html",
    )

    request = rf.get("/")
    request.user = player
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    cards = cards_for(club, viewer, cards=[staff_card])
    assert len(cards) == 0


def test_privacy_staff_card_visible_to_gm(club, game_master, rf):
    from player_characters.stats import Card

    def staff_build(club, viewer):
        return {"secret": "staff only"}

    staff_card = Card(
        key="staff_only",
        title="Staff Card",
        blurb="",
        audience="staff",
        position=10,
        build=staff_build,
        template="x.html",
    )

    request = rf.get("/")
    request.user = game_master
    request.club = club
    request.membership = Membership.objects.get(user=game_master, club=club)
    viewer = request_viewer(request)

    cards = cards_for(club, viewer, cards=[staff_card])
    assert len(cards) == 1
    assert cards[0]["data"]["secret"] == "staff only"


def test_privacy_amounts_removed_for_player(club, player, rf):
    from player_characters.stats import Card

    def all_build(club, viewer):
        if viewer.sees_amounts:
            return {"amount": 1000, "name": "Test"}
        return {"name": "Test"}

    all_card = Card(
        key="all_card",
        title="All Card",
        blurb="",
        audience="all",
        position=10,
        build=all_build,
        template="x.html",
    )

    request = rf.get("/")
    request.user = player
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    cards = cards_for(club, viewer, cards=[all_card])
    assert "amount" not in cards[0]["data"]


def test_privacy_amounts_present_for_gm(club, game_master, rf):
    from player_characters.stats import Card

    def all_build(club, viewer):
        if viewer.sees_amounts:
            return {"amount": 1000, "name": "Test"}
        return {"name": "Test"}

    all_card = Card(
        key="all_card",
        title="All Card",
        blurb="",
        audience="all",
        position=10,
        build=all_build,
        template="x.html",
    )

    request = rf.get("/")
    request.user = game_master
    request.club = club
    request.membership = Membership.objects.get(user=game_master, club=club)
    viewer = request_viewer(request)

    cards = cards_for(club, viewer, cards=[all_card])
    assert cards[0]["data"]["amount"] == 1000


# ---------------------------------------------------------------------------
# Whole page query bound
# ---------------------------------------------------------------------------
def test_whole_page_query_bound(client, club, player, login, django_assert_max_num_queries):
    client = login(player)
    with django_assert_max_num_queries(30):
        resp = client.get(reverse("characters:stats", args=[club.slug]))
    assert resp.status_code == 200
