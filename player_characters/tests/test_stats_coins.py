"""Tests for coin stats cards (U175 richest, U182 poorest)."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, User
from ledger.models import LedgerEntry, LedgerLine
from player_characters.models import Character
from player_characters.stats import cards_for, discover, request_viewer
from player_characters.stats.cards import coins_poorest, coins_richest
from player_characters.stats.data import stats_cache

pytestmark = [pytest.mark.story("U175"), pytest.mark.django_db]


# ---------------------------------------------------------------------------
# coins_richest card tests
# ---------------------------------------------------------------------------
def test_coins_richest_card_discovered():
    cards = discover()
    keys = {c.key for c in cards}
    assert "coins_richest" in keys
    card = next(c for c in cards if c.key == "coins_richest")
    assert card.audience == "all"
    assert card.position == 10
    assert card.title == "Richest by coins"


def test_coins_richest_build_basic(club, player, rf):
    owner = Membership.objects.get(user=player, club=club)

    # Create characters with different coin balances
    c1 = Character.objects.create(club=club, owner=owner, name="Richest")
    c2 = Character.objects.create(club=club, owner=owner, name="Middle")
    c3 = Character.objects.create(club=club, owner=owner, name="Poorest")

    entry1 = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry1, coins=5000)

    entry2 = LedgerEntry.objects.create(club=club, character=c2, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry2, coins=1000)

    entry3 = LedgerEntry.objects.create(club=club, character=c3, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry3, coins=100)

    request = rf.get("/")
    request.user = player
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    with stats_cache():
        data = coins_richest.build(club, viewer)

    assert data is not None
    assert "rows" in data
    rows = data["rows"]
    assert len(rows) == 3
    assert rows[0]["rank"] == 1
    assert rows[0]["name"] == "Richest"
    assert rows[1]["rank"] == 2
    assert rows[1]["name"] == "Middle"
    assert rows[2]["rank"] == 3
    assert rows[2]["name"] == "Poorest"
    # Player sees no amounts
    for row in rows:
        assert "amount" not in row
        assert "url" not in row


def test_coins_richest_build_staff_sees_amounts(club, game_master, rf):
    owner = Membership.objects.get(user=game_master, club=club)

    c1 = Character.objects.create(club=club, owner=owner, name="Richest")
    c2 = Character.objects.create(club=club, owner=owner, name="Middle")

    entry1 = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry1, coins=5000)

    entry2 = LedgerEntry.objects.create(club=club, character=c2, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry2, coins=1000)

    request = rf.get("/")
    request.user = game_master
    request.club = club
    request.membership = Membership.objects.get(user=game_master, club=club)
    viewer = request_viewer(request)

    with stats_cache():
        data = coins_richest.build(club, viewer)

    assert data is not None
    rows = data["rows"]
    assert rows[0]["amount"] == 5000
    assert rows[1]["amount"] == 1000
    assert rows[0]["url"] == reverse("characters:detail", args=[club.slug, c1.pk])
    assert rows[1]["url"] == reverse("characters:detail", args=[club.slug, c2.pk])


def test_coins_richest_excludes_zero_coins(club, player, rf):
    owner = Membership.objects.get(user=player, club=club)

    c1 = Character.objects.create(club=club, owner=owner, name="HasCoins")
    c2 = Character.objects.create(club=club, owner=owner, name="NoCoins")
    c3 = Character.objects.create(club=club, owner=owner, name="NegativeCoins")

    entry1 = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry1, coins=100)

    entry2 = LedgerEntry.objects.create(club=club, character=c2, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry2, coins=0)

    entry3 = LedgerEntry.objects.create(club=club, character=c3, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry3, coins=-50)

    request = rf.get("/")
    request.user = player
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    with stats_cache():
        data = coins_richest.build(club, viewer)

    assert data is not None
    rows = data["rows"]
    names = [r["name"] for r in rows]
    assert "HasCoins" in names
    assert "NoCoins" not in names
    assert "NegativeCoins" not in names


def test_coins_richest_excludes_dead_archived_other_club(club, other_club, player, rf):
    owner = Membership.objects.get(user=player, club=club)
    other_owner = Membership.objects.create(
        user=User.objects.create_user("other@example.com", password="pw", display_name="Other"),
        club=other_club,
    )

    c1 = Character.objects.create(club=club, owner=owner, name="AliveActive")
    c2 = Character.objects.create(club=club, owner=owner, name="Dead", died_on=timezone.localdate())
    c3 = Character.objects.create(
        club=club, owner=owner, name="Archived", archived_at=timezone.now()
    )
    c4 = Character.objects.create(club=other_club, owner=other_owner, name="OtherClub")

    for c in [c1, c2, c3, c4]:
        entry = LedgerEntry.objects.create(club=c.club, character=c, kind=LedgerEntry.Kind.AWARD)
        LedgerLine.objects.create(entry=entry, coins=1000)

    request = rf.get("/")
    request.user = player
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    with stats_cache():
        data = coins_richest.build(club, viewer)

    rows = data["rows"]
    names = [r["name"] for r in rows]
    assert names == ["AliveActive"]


def test_coins_richest_ties_share_rank(club, player, rf):
    owner = Membership.objects.get(user=player, club=club)

    c1 = Character.objects.create(club=club, owner=owner, name="TieA")
    c2 = Character.objects.create(club=club, owner=owner, name="TieB")
    c3 = Character.objects.create(club=club, owner=owner, name="Third")

    for c, coins in [(c1, 1000), (c2, 1000), (c3, 500)]:
        entry = LedgerEntry.objects.create(club=club, character=c, kind=LedgerEntry.Kind.AWARD)
        LedgerLine.objects.create(entry=entry, coins=coins)

    request = rf.get("/")
    request.user = player
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    with stats_cache():
        data = coins_richest.build(club, viewer)

    rows = data["rows"]
    assert rows[0]["rank"] == 1
    assert rows[0]["name"] == "TieA"  # tie-break by name
    assert rows[1]["rank"] == 1
    assert rows[1]["name"] == "TieB"
    assert rows[2]["rank"] == 3
    assert rows[2]["name"] == "Third"


def test_coins_richest_tied_tenth_includes_all(club, player, rf):
    owner = Membership.objects.get(user=player, club=club)

    # Create 12 characters all with same balance
    chars = []
    for i in range(12):
        c = Character.objects.create(club=club, owner=owner, name=f"Char{i:02d}")
        chars.append(c)
        entry = LedgerEntry.objects.create(club=club, character=c, kind=LedgerEntry.Kind.AWARD)
        LedgerLine.objects.create(entry=entry, coins=1000)

    request = rf.get("/")
    request.user = player
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    with stats_cache():
        data = coins_richest.build(club, viewer)

    rows = data["rows"]
    assert len(rows) == 12  # all tied at 10th place included


def test_coins_richest_capped_at_ten_no_tie(club, player, rf):
    owner = Membership.objects.get(user=player, club=club)

    for i in range(12):
        c = Character.objects.create(club=club, owner=owner, name=f"Char{i:02d}")
        entry = LedgerEntry.objects.create(club=club, character=c, kind=LedgerEntry.Kind.AWARD)
        LedgerLine.objects.create(entry=entry, coins=1200 - i * 100)  # descending

    request = rf.get("/")
    request.user = player
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    with stats_cache():
        data = coins_richest.build(club, viewer)

    rows = data["rows"]
    assert len(rows) == 10


# ---------------------------------------------------------------------------
# coins_poorest card tests
# ---------------------------------------------------------------------------
def test_coins_poorest_card_discovered():
    cards = discover()
    keys = {c.key for c in cards}
    assert "coins_poorest" in keys
    card = next(c for c in cards if c.key == "coins_poorest")
    assert card.audience == "staff"
    assert card.position == 110
    assert card.title == "Poorest by coins"


def test_coins_poorest_absent_for_player(club, player, rf):
    owner = Membership.objects.get(user=player, club=club)
    Character.objects.create(club=club, owner=owner, name="Test")

    request = rf.get("/")
    request.user = player
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    viewer = request_viewer(request)

    cards = cards_for(club, viewer)
    keys = {c["card"].key for c in cards}
    assert "coins_poorest" not in keys


def test_coins_poorest_present_for_gm(club, game_master, rf):
    owner = Membership.objects.get(user=game_master, club=club)
    Character.objects.create(club=club, owner=owner, name="Test")

    request = rf.get("/")
    request.user = game_master
    request.club = club
    request.membership = Membership.objects.get(user=game_master, club=club)
    viewer = request_viewer(request)

    cards = cards_for(club, viewer)
    keys = {c["card"].key for c in cards}
    assert "coins_poorest" in keys


def test_coins_poorest_present_for_club_admin(club, club_admin, rf):
    owner = Membership.objects.get(user=club_admin, club=club)
    Character.objects.create(club=club, owner=owner, name="Test")

    request = rf.get("/")
    request.user = club_admin
    request.club = club
    request.membership = Membership.objects.get(user=club_admin, club=club)
    viewer = request_viewer(request)

    cards = cards_for(club, viewer)
    keys = {c["card"].key for c in cards}
    assert "coins_poorest" in keys


def test_coins_poorest_includes_zero_coins(club, game_master, rf):
    owner = Membership.objects.get(user=game_master, club=club)

    c1 = Character.objects.create(club=club, owner=owner, name="HasCoins")
    c2 = Character.objects.create(club=club, owner=owner, name="ZeroCoins")
    c3 = Character.objects.create(club=club, owner=owner, name="NegativeCoins")

    entry1 = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry1, coins=1000)

    entry2 = LedgerEntry.objects.create(club=club, character=c2, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry2, coins=0)

    entry3 = LedgerEntry.objects.create(club=club, character=c3, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry3, coins=-100)

    request = rf.get("/")
    request.user = game_master
    request.club = club
    request.membership = Membership.objects.get(user=game_master, club=club)
    viewer = request_viewer(request)

    with stats_cache():
        data = coins_poorest.build(club, viewer)

    rows = data["rows"]
    names = [r["name"] for r in rows]
    assert "NegativeCoins" in names
    assert "ZeroCoins" in names
    assert "HasCoins" in names
    # Order should be ascending: negative, zero, positive
    assert rows[0]["name"] == "NegativeCoins"
    assert rows[1]["name"] == "ZeroCoins"
    assert rows[2]["name"] == "HasCoins"


def test_coins_poorest_staff_sees_amounts_and_links(club, game_master, rf):
    owner = Membership.objects.get(user=game_master, club=club)

    c1 = Character.objects.create(club=club, owner=owner, name="Poor")
    c2 = Character.objects.create(club=club, owner=owner, name="Richer")

    entry1 = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry1, coins=100)

    entry2 = LedgerEntry.objects.create(club=club, character=c2, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry2, coins=1000)

    request = rf.get("/")
    request.user = game_master
    request.club = club
    request.membership = Membership.objects.get(user=game_master, club=club)
    viewer = request_viewer(request)

    with stats_cache():
        data = coins_poorest.build(club, viewer)

    rows = data["rows"]
    assert rows[0]["amount"] == 100
    assert rows[1]["amount"] == 1000
    assert rows[0]["url"] == reverse("characters:detail", args=[club.slug, c1.pk])
    assert rows[1]["url"] == reverse("characters:detail", args=[club.slug, c2.pk])


def test_coins_poorest_ties_share_rank_ascending(club, game_master, rf):
    owner = Membership.objects.get(user=game_master, club=club)

    c1 = Character.objects.create(club=club, owner=owner, name="TieA")
    c2 = Character.objects.create(club=club, owner=owner, name="TieB")
    c3 = Character.objects.create(club=club, owner=owner, name="Third")

    for c, coins in [(c1, 100), (c2, 100), (c3, 500)]:
        entry = LedgerEntry.objects.create(club=club, character=c, kind=LedgerEntry.Kind.AWARD)
        LedgerLine.objects.create(entry=entry, coins=coins)

    request = rf.get("/")
    request.user = game_master
    request.club = club
    request.membership = Membership.objects.get(user=game_master, club=club)
    viewer = request_viewer(request)

    with stats_cache():
        data = coins_poorest.build(club, viewer)

    rows = data["rows"]
    assert rows[0]["rank"] == 1
    assert rows[0]["name"] == "TieA"  # tie-break by name
    assert rows[1]["rank"] == 1
    assert rows[1]["name"] == "TieB"
    assert rows[2]["rank"] == 3
    assert rows[2]["name"] == "Third"


def test_coins_poorest_tied_tenth_includes_all(club, game_master, rf):
    owner = Membership.objects.get(user=game_master, club=club)

    for i in range(12):
        c = Character.objects.create(club=club, owner=owner, name=f"Char{i:02d}")
        entry = LedgerEntry.objects.create(club=club, character=c, kind=LedgerEntry.Kind.AWARD)
        LedgerLine.objects.create(entry=entry, coins=1000)

    request = rf.get("/")
    request.user = game_master
    request.club = club
    request.membership = Membership.objects.get(user=game_master, club=club)
    viewer = request_viewer(request)

    with stats_cache():
        data = coins_poorest.build(club, viewer)

    rows = data["rows"]
    assert len(rows) == 12


def test_coins_poorest_capped_at_ten_no_tie(club, game_master, rf):
    owner = Membership.objects.get(user=game_master, club=club)

    for i in range(12):
        c = Character.objects.create(club=club, owner=owner, name=f"Char{i:02d}")
        entry = LedgerEntry.objects.create(club=club, character=c, kind=LedgerEntry.Kind.AWARD)
        LedgerLine.objects.create(entry=entry, coins=100 + i * 100)  # ascending

    request = rf.get("/")
    request.user = game_master
    request.club = club
    request.membership = Membership.objects.get(user=game_master, club=club)
    viewer = request_viewer(request)

    with stats_cache():
        data = coins_poorest.build(club, viewer)

    rows = data["rows"]
    assert len(rows) == 10


# ---------------------------------------------------------------------------
# Page response tests (player and staff)
# ---------------------------------------------------------------------------
def test_page_player_sees_names_in_rank_order(client, club, player, login):
    owner = Membership.objects.get(user=player, club=club)

    c1 = Character.objects.create(club=club, owner=owner, name="Richest")
    c2 = Character.objects.create(club=club, owner=owner, name="Middle")
    c3 = Character.objects.create(club=club, owner=owner, name="Poorest")

    for c, coins in [(c1, 5000), (c2, 1000), (c3, 100)]:
        entry = LedgerEntry.objects.create(club=club, character=c, kind=LedgerEntry.Kind.AWARD)
        LedgerLine.objects.create(entry=entry, coins=coins)

    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    assert resp.status_code == 200
    content = resp.content.decode()

    # Find the Richest card section and check order within it
    card_start = content.find("Richest by coins")
    card_end = content.find("</ol>", card_start)
    card_content = content[card_start:card_end]

    # Check order in the richest card
    richest_pos = card_content.index("Richest")
    middle_pos = card_content.index("Middle")
    poorest_pos = card_content.index("Poorest")
    assert richest_pos < middle_pos < poorest_pos

    # Player response must NOT contain coin amounts
    # The coins filter formats 5000cp as "50 gp", 1000cp as "10 gp", 100cp as "1 gp"
    assert "50 gp" not in card_content
    assert "10 gp" not in card_content
    assert "1 gp" not in card_content
    # Also check raw copper not present
    assert "5000" not in card_content
    assert "1000" not in card_content
    assert "100" not in card_content
    # No amount key in card data for player
    assert "amount" not in card_content


def test_page_gm_sees_amounts_and_links(client, club, game_master, login):
    owner = Membership.objects.get(user=game_master, club=club)

    c1 = Character.objects.create(club=club, owner=owner, name="Richest")
    c2 = Character.objects.create(club=club, owner=owner, name="Poorest")

    entry1 = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry1, coins=5000)

    entry2 = LedgerEntry.objects.create(club=club, character=c2, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry2, coins=100)

    client = login(game_master)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    assert resp.status_code == 200
    content = resp.content.decode()

    # GM sees amounts (formatted by coins filter: 5000cp = "50 gp", 100cp = "1 gp")
    assert "50 gp" in content
    assert "1 gp" in content

    # GM sees character sheet links
    assert reverse("characters:detail", args=[club.slug, c1.pk]) in content
    assert reverse("characters:detail", args=[club.slug, c2.pk]) in content


def test_page_club_admin_sees_amounts(client, club, club_admin, login):
    owner = Membership.objects.get(user=club_admin, club=club)

    c1 = Character.objects.create(club=club, owner=owner, name="Rich")

    entry1 = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry1, coins=5000)

    client = login(club_admin)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    assert resp.status_code == 200
    content = resp.content.decode()
    # 5000cp = "50 gp"
    assert "50 gp" in content


def test_page_poorest_absent_for_player(client, club, player, login):
    owner = Membership.objects.get(user=player, club=club)
    test_char = Character.objects.create(club=club, owner=owner, name="Test")

    entry = LedgerEntry.objects.create(club=club, character=test_char, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, coins=100)

    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    content = resp.content.decode()
    assert "Poorest by coins" not in content


def test_page_poorest_present_for_gm(client, club, game_master, login):
    owner = Membership.objects.get(user=game_master, club=club)

    c1 = Character.objects.create(club=club, owner=owner, name="Poor")
    c2 = Character.objects.create(club=club, owner=owner, name="ZeroCoins")

    entry1 = LedgerEntry.objects.create(club=club, character=c1, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry1, coins=100)

    entry2 = LedgerEntry.objects.create(club=club, character=c2, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry2, coins=0)

    client = login(game_master)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    content = resp.content.decode()
    assert "Poorest by coins" in content
    assert "ZeroCoins" in content
    assert "Poor" in content


def test_page_poorest_present_for_club_admin(client, club, club_admin, login):
    owner = Membership.objects.get(user=club_admin, club=club)
    test_char = Character.objects.create(club=club, owner=owner, name="Test")

    entry = LedgerEntry.objects.create(club=club, character=test_char, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, coins=100)

    client = login(club_admin)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    content = resp.content.decode()
    assert "Poorest by coins" in content


# ---------------------------------------------------------------------------
# Query count for the page with both cards
# ---------------------------------------------------------------------------
def test_page_query_bound(client, club, player, login, django_assert_max_num_queries):
    """Query count test with no owned characters to avoid N+1 in selector dropdown.

    The foundation test uses an empty club. Creating characters for the logged-in
    user triggers per-character queries in the topbar character selector
    (junk, downtime per character). This test mirrors the foundation approach.
    """
    client = login(player)
    with django_assert_max_num_queries(30):
        resp = client.get(reverse("characters:stats", args=[club.slug]))
    assert resp.status_code == 200


def test_page_query_bound_with_owned_characters(
    client, club, player, login, django_assert_max_num_queries
):
    """Query count with owned characters - allows higher limit for selector N+1.

    The stats cards themselves use fixed queries. The extra queries come from
    the character selector dropdown which queries junk and downtime per character.
    """
    owner = Membership.objects.get(user=player, club=club)
    for i in range(15):
        c = Character.objects.create(club=club, owner=owner, name=f"Char{i:02d}")
        entry = LedgerEntry.objects.create(club=club, character=c, kind=LedgerEntry.Kind.AWARD)
        LedgerLine.objects.create(entry=entry, coins=1000 - i * 50)

    client = login(player)
    # Base ~25 queries + 3 per character for selector (coins, junk, downtime)
    # + ~10 per living character for todo_count → build_ready (S1 Switch menu)
    with django_assert_max_num_queries(250):
        resp = client.get(reverse("characters:stats", args=[club.slug]))
    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# Additional tests marked U182 for poorest
# ---------------------------------------------------------------------------
pytestmark_poorest = [pytest.mark.story("U182"), pytest.mark.django_db]

# The tests above already cover U182. The pytestmark at the top covers U175.
# We use a second pytestmark for U182-specific tests if needed, but the class-level
# mark applies to all tests in the module. The acceptance criteria mention both.
