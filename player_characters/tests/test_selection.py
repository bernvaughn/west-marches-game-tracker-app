import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts import approvals
from accounts.models import Membership
from player_characters import life
from player_characters.models import Character, SelectedCharacter
from player_characters.selection import selected_character
from player_characters.selector_context import character_selector_context
from rewards.models import OutsideRewardsDismissal

pytestmark = pytest.mark.django_db


def _char(club, user, name):
    return Character.objects.create(
        club=club, owner=Membership.objects.get(user=user, club=club), name=name
    )


def _url(club):
    return reverse("characters:select", args=[club.slug])


def _req(rf, user, club):
    request = rf.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.filter(user=user, club=club).first()
    return request


@pytest.fixture
def two(club, player):
    return _char(club, player, "Aria"), _char(club, player, "Wren")


@pytest.mark.story("U24")
def test_select_saves_per_club(login, club, other_club, player, two):
    Membership.objects.create(user=player, club=other_club)
    b = _char(other_club, player, "Bram")
    _char(other_club, player, "Cade")
    client = login(player)
    assert client.post(_url(club), {"character": two[1].pk}).status_code == 302
    client.post(_url(other_club), {"character": b.pk})
    assert SelectedCharacter.objects.get(membership__club=club).character == two[1]
    assert SelectedCharacter.objects.get(membership__club=other_club).character == b


@pytest.mark.story("U24")
def test_other_players_character_refused(login, club, player, other_player, two):
    theirs = _char(club, other_player, "Borin")
    assert login(player).post(_url(club), {"character": theirs.pk}).status_code == 403
    assert not SelectedCharacter.objects.exists()


@pytest.mark.story("U24")
def test_foreign_club_character_404(login, club, other_club, player, two):
    Membership.objects.create(user=player, club=other_club)
    foreign = _char(other_club, player, "Fenn")
    assert login(player).post(_url(club), {"character": foreign.pk}).status_code == 404
    assert login(player).post(_url(club), {"character": "x"}).status_code == 404


@pytest.mark.story("U24")
def test_single_character_always_selected(rf, club, player, character, other_player):
    other = _char(club, other_player, "Borin")
    SelectedCharacter.objects.create(
        membership=Membership.objects.get(user=player, club=club), character=other
    )
    assert selected_character(_req(rf, player, club)) == character


@pytest.mark.story("U24")
def test_handover_fallback(rf, club, player, other_player, two):
    aria, wren = two
    membership = Membership.objects.get(user=player, club=club)
    SelectedCharacter.objects.create(membership=membership, character=wren)
    assert selected_character(_req(rf, player, club)) == wren
    wren.owner = Membership.objects.get(user=other_player, club=club)
    wren.save()
    assert selected_character(_req(rf, player, club)) == aria
    aria.owner = wren.owner
    aria.save()
    assert selected_character(_req(rf, player, club)) is None


@pytest.mark.story("U24")
@pytest.mark.parametrize("target", ["https://evil.example/", "//evil.example", "javascript:x"])
def test_unsafe_next_goes_home(login, club, player, two, target):
    r = login(player).post(_url(club), {"character": two[0].pk, "next": target})
    assert r.url == reverse("club_home", args=[club.slug])


@pytest.mark.story("U24")
def test_safe_next_and_get(login, club, player, two):
    client = login(player)
    nxt = f"/c/{club.slug}/characters/directory/"
    r = client.post(_url(club), {"character": two[0].pk, "next": nxt})
    assert r.url == nxt
    assert client.get(_url(club)).status_code == 405


@pytest.mark.story("U24")
def test_gm_and_superuser(login, club, game_master, site_admin):
    _char(club, game_master, "Gwen")
    assert b"Acting as Gwen" in login(game_master).get(f"/c/{club.slug}/characters/").content
    r = login(site_admin).get(f"/c/{club.slug}/characters/")
    assert b"No character" in r.content


@pytest.mark.story("U25")
def test_navbar_name_and_dropdown(login, club, player, character):
    html = login(player).get(f"/c/{club.slug}/characters/directory/").content.decode()
    assert "Player" in html and "Acting as Aria" in html and "<select" not in html


@pytest.mark.story("U25")
def test_navbar_dropdown_with_two(login, club, player, two):
    html = login(player).get(f"/c/{club.slug}/characters/directory/").content.decode()
    assert 'name="character"' in html and "Wren" in html


@pytest.mark.story("U25")
def test_navbar_no_character(login, club, player):
    assert b"No character" in login(player).get(f"/c/{club.slug}/characters/directory/").content


@pytest.mark.story("U25")
def test_selector_isolated_between_clubs(login, club, other_club, player, two):
    Membership.objects.create(user=player, club=other_club)
    _char(other_club, player, "Secretname")
    _char(other_club, player, "Othername")
    html = login(player).get(f"/c/{club.slug}/characters/directory/").content.decode()
    assert "Secretname" not in html and "Othername" not in html


@pytest.mark.story("U25")
def test_approvals_contract(rf, monkeypatch, club, player):
    monkeypatch.setattr(approvals, "_providers", [])
    approvals.register(lambda r: ("Batches", 2, "/x/"))
    approvals.register(lambda r: None)
    approvals.register(lambda r: ("Zero", 0, "/y/"))
    ctx = approvals.context_processor(_req(rf, player, club))
    assert ctx["approvals_total"] == 2
    assert [a.label for a in ctx["approvals"]] == ["Batches"]


@pytest.mark.story("U24")
def test_demo_gives_alice_three_characters(db):
    from django.core.management import call_command

    call_command("seed_demo")
    call_command("seed_demo")
    assert Character.objects.filter(owner__user__email="alice@example.com").count() == 3


@pytest.fixture
def aria(club, player):
    membership = Membership.objects.get(user=player, club=club)
    return Character.objects.create(
        club=club,
        owner=membership,
        name="Aria",
        level=3,
        char_class="Ranger",
        species="Human",
    )


@pytest.fixture
def borin(club, player):
    membership = Membership.objects.get(user=player, club=club)
    return Character.objects.create(
        club=club,
        owner=membership,
        name="Borin",
        level=2,
        char_class="Fighter",
        species="Dwarf",
    )


@pytest.fixture
def other_char(other_club, other_player):
    membership = Membership.objects.create(user=other_player, club=other_club)
    return Character.objects.create(
        club=other_club,
        owner=membership,
        name="Other",
        level=1,
        char_class="Wizard",
        species="Elf",
    )


@pytest.mark.story("S3")
def test_character_preview_returns_json(login, club, player, aria):
    client = login(player)
    url = reverse("characters:preview", args=[club.slug, aria.pk])
    response = client.get(url)
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Aria"
    assert data["level"] == 3
    assert data["class"] == "Ranger"
    assert data["species"] == "Human"
    assert "coins_available" in data
    assert "junk_count" in data
    assert "junk_value" in data
    assert "downtime" in data


@pytest.mark.story("S3")
def test_character_preview_other_players_character_404(login, club, player, other_char):
    client = login(player)
    url = reverse("characters:preview", args=[club.slug, other_char.pk])
    response = client.get(url)
    assert response.status_code == 404


@pytest.mark.story("S3")
def test_character_preview_nonexistent_404(login, club, player):
    client = login(player)
    url = reverse("characters:preview", args=[club.slug, 9999])
    response = client.get(url)
    assert response.status_code == 404


@pytest.mark.story("S3")
def test_character_preview_includes_downtime(login, club, player, aria):
    from downtime.models import DowntimePointEntry

    DowntimePointEntry.objects.create(
        character=aria, delta=2, kind=DowntimePointEntry.Kind.AWARD, note="Test award"
    )
    client = login(player)
    url = reverse("characters:preview", args=[club.slug, aria.pk])
    response = client.get(url)
    assert response.status_code == 200
    data = response.json()
    assert data["downtime"] == 2


@pytest.mark.story("S3")
def test_character_preview_coins_available(login, club, player, aria):
    from ledger.models import LedgerEntry
    from ledger.services import Line, record

    # Award some coins
    record(
        character=aria,
        kind=LedgerEntry.Kind.AWARD,
        lines=[Line(coins=5000)],  # 50 gp
        note="Test award",
    )
    client = login(player)
    url = reverse("characters:preview", args=[club.slug, aria.pk])
    response = client.get(url)
    assert response.status_code == 200
    data = response.json()
    assert data["coins_available"] == "50 gp"


# --- S1: Switch menu shows what each character needs ---


@pytest.fixture
def dead_char(club, player):
    membership = Membership.objects.get(user=player, club=club)
    c = Character.objects.create(
        club=club,
        owner=membership,
        name="DeadAria",
        level=3,
        char_class="Ranger",
        species="Human",
    )
    from django.utils import timezone

    from player_characters.life import mark_dead

    mark_dead(c, by=membership, died_on=timezone.localdate())
    return c


@pytest.fixture
def archived_char(club, player):
    membership = Membership.objects.get(user=player, club=club)
    c = Character.objects.create(
        club=club,
        owner=membership,
        name="ArchivedAria",
        level=3,
        char_class="Ranger",
        species="Human",
    )
    from player_characters.life import archive

    archive(c, by=membership)
    return c


@pytest.fixture
def complete_char(club, player):
    """Complete character with all fields filled in - no info rows in Ready card."""
    membership = Membership.objects.get(user=player, club=club)
    return Character.objects.create(
        club=club,
        owner=membership,
        name="Complete",
        level=3,
        char_class="Fighter",
        species="Human",
        background="Soldier",
        max_hp=10,
        armor_class=12,
        strength=10,
        dexterity=14,
        constitution=12,
        intelligence=13,
        wisdom=15,
        charisma=11,
        description="Bold",
        starting_equipment_claimed=True,
    )


@pytest.fixture
def incomplete_char(club, player):
    """Character missing class/species/background -> has info rows in Ready card."""
    membership = Membership.objects.get(user=player, club=club)
    return Character.objects.create(
        club=club,
        owner=membership,
        name="Incomplete",
        # Missing char_class, species, background
    )


@pytest.mark.story("S1")
def test_character_selector_context_todo_requires_request(rf, club, player, character):
    """character_selector_context without request has todo=0."""
    ctx = character_selector_context(character)
    assert ctx["todo"] == 0


@pytest.mark.story("S1")
def test_character_selector_context_todo_zero_for_living_no_ready(rf, club, player, complete_char):
    """Living character with nothing on Ready card has todo=0."""
    OutsideRewardsDismissal.objects.create(character=complete_char)
    request = rf.get("/")
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)

    ctx = character_selector_context(complete_char, request)
    assert ctx["todo"] == 0


@pytest.mark.story("S1")
def test_character_selector_context_todo_for_incomplete(rf, club, player, incomplete_char):
    """Character missing class/species has info rows -> todo > 0."""
    request = rf.get("/")
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)

    ctx = character_selector_context(incomplete_char, request)
    assert ctx["todo"] >= 2  # at least class/species + level/HP/AC + abilities


@pytest.mark.story("S1")
def test_character_selector_context_todo_zero_for_dead(rf, club, player, dead_char):
    """Dead character has todo=0 (skips build_ready)."""
    request = rf.get("/")
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)

    ctx = character_selector_context(dead_char, request)
    assert ctx["todo"] == 0
    assert not life.can_act(dead_char)


@pytest.mark.story("S1")
def test_character_selector_context_todo_zero_for_archived(rf, club, player, archived_char):
    """Archived character has todo=0 (skips build_ready)."""
    request = rf.get("/")
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)

    ctx = character_selector_context(archived_char, request)
    assert ctx["todo"] == 0
    assert not life.can_act(archived_char)


@pytest.mark.story("S1")
def test_character_selector_context_coins_formatted(rf, club, player, character):
    """Coins are formatted as string like '50 gp 5 sp'."""
    from ledger.models import LedgerEntry
    from ledger.services import Line, record

    record(character=character, kind=LedgerEntry.Kind.AWARD, lines=[Line(coins=5005)], note="Test")
    request = rf.get("/")
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)

    ctx = character_selector_context(character, request)
    assert ctx["coins"] == "50 gp 5 cp"


@pytest.mark.story("S1")
def test_preview_json_includes_todo(login, club, player, aria):
    """Preview JSON includes todo field."""
    client = login(player)
    url = reverse("characters:preview", args=[club.slug, aria.pk])
    response = client.get(url)
    assert response.status_code == 200
    data = response.json()
    assert "todo" in data
    assert isinstance(data["todo"], int)


@pytest.mark.story("S1")
def test_preview_json_todo_zero_for_dead(login, club, player, dead_char):
    """Preview JSON todo is 0 for dead character."""
    client = login(player)
    url = reverse("characters:preview", args=[club.slug, dead_char.pk])
    response = client.get(url)
    assert response.status_code == 200
    data = response.json()
    assert data["todo"] == 0


@pytest.mark.story("S1")
def test_topbar_selector_shows_coins_and_todo_slot(login, club, player, incomplete_char):
    """Top-bar selector has a to-do slot and one badge loader; the fragment shows the count."""
    # Need a second character to make the dropdown appear
    membership = Membership.objects.get(user=player, club=club)
    Character.objects.create(
        club=club, owner=membership, name="Other", char_class="Fighter", species="Human"
    )
    client = login(player)
    html = client.get(f"/c/{club.slug}/characters/directory/").content.decode()
    assert "Incomplete" in html
    # The badge loads after the page: a slot keeps its space
    assert f"wm-todo-slot-{incomplete_char.pk}" in html
    fragment_url = reverse("characters:todo_badges", args=[club.slug])
    assert html.count(f'hx-get="{fragment_url}"') == 1
    assert "data-wm-quiet-errors" in html
    assert 'hx-trigger="load"' in html
    assert 'hx-swap="none"' in html
    # The fragment fills the slot with the real count
    fragment = client.get(fragment_url).content.decode()
    assert "to do" in fragment
    assert f"wm-todo-slot-{incomplete_char.pk}" in fragment


@pytest.mark.story("S1")
def test_topbar_selector_no_badge_when_todo_zero(login, club, player, complete_char):
    """Complete character keeps an empty slot; the fragment sends it no badge."""
    # Need a second character to make the dropdown appear (also complete)
    membership = Membership.objects.get(user=player, club=club)
    OutsideRewardsDismissal.objects.create(character=complete_char)
    other = Character.objects.create(
        club=club,
        owner=membership,
        name="Other",
        level=3,
        char_class="Fighter",
        species="Human",
        background="Soldier",
        max_hp=10,
        armor_class=12,
        strength=10,
        dexterity=14,
        constitution=12,
        intelligence=13,
        wisdom=15,
        charisma=11,
        description="Bold",
        starting_equipment_claimed=True,
    )
    OutsideRewardsDismissal.objects.create(character=other)
    client = login(player)
    html = client.get(f"/c/{club.slug}/characters/directory/").content.decode()
    # Complete character has no info rows -> todo=0, slot keeps the space
    assert f"wm-todo-slot-{complete_char.pk}" in html
    # The fragment sends nothing for a complete character
    fragment_url = reverse("characters:todo_badges", args=[club.slug])
    fragment = client.get(fragment_url).content.decode()
    assert f"wm-todo-slot-{complete_char.pk}" not in fragment


@pytest.mark.story("S1")
def test_topbar_selector_dead_no_todo_badge(login, club, player, dead_char):
    """Dead character shows no 'to do' badge (but shows life badge)."""
    membership = Membership.objects.get(user=player, club=club)
    Character.objects.create(
        club=club, owner=membership, name="Other", char_class="Fighter", species="Human"
    )
    client = login(player)
    html = client.get(f"/c/{club.slug}/characters/directory/").content.decode()
    assert "Died" in html  # life badge
    # The dead character should have todo=0, so no 'to do' badge
    # Find the dead character's row - it should not contain 'to do'

    # Dead characters get no slot at all
    assert f"wm-todo-slot-{dead_char.pk}" not in html
    # Check that the dead character's row doesn't have 'to do'
    # The row contains the name and life badge but not 'to do'
    dead_section = html[html.find("DeadAria") : html.find("DeadAria") + 200]
    assert "to do" not in dead_section


@pytest.mark.story("S1")
def test_todo_equals_not_done_rows(rf, club, player, incomplete_char):
    """N equals not-done rows from build_ready."""
    from django.utils import timezone

    from accounts.dashboard_ready import build_ready

    request = rf.get("/")
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)

    ctx = character_selector_context(incomplete_char, request)
    ready = build_ready(request, club, incomplete_char, request.membership, timezone.now())
    not_done = sum(1 for r in ready["rows"] if not r["done"])
    assert ctx["todo"] == not_done


@pytest.mark.story("S1")
def test_selector_context_memoised(rf, club, player, character):
    """Two calls to all_characters_selector_context on same request run no extra queries."""
    from player_characters.selector_context import all_characters_selector_context

    request = rf.get("/")
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)

    # First call
    with CaptureQueriesContext(connection) as ctx1:
        all_characters_selector_context(request)
    q1 = len(ctx1.captured_queries)

    # Second call
    with CaptureQueriesContext(connection) as ctx2:
        all_characters_selector_context(request)
    q2 = len(ctx2.captured_queries)

    # Second call should use memoised result (minimal queries, just cache lookup)
    assert q2 <= q1
    assert q2 <= 2  # Allow a couple of cache lookups


@pytest.mark.story("S1")
def test_query_bound_per_character(django_assert_max_num_queries, club, player):
    """Per-character query growth should be bounded."""
    # Create multiple characters
    membership = Membership.objects.get(user=player, club=club)
    # Baseline: 1 character
    Character.objects.create(
        club=club,
        owner=membership,
        name="Char0",
        char_class="Fighter",
        species="Human",
    )

    # Measure queries with 1 character
    # To-dos no longer count here: own_characters plus per-character coins,
    # junk and downtime only.
    with django_assert_max_num_queries(25):
        from player_characters.selector_context import all_characters_selector_context

        request = type("Request", (), {"club": club, "membership": membership})()
        all_characters_selector_context(request)

    # Add 2 more characters (total 3): each living character costs coins, junk
    # and downtime queries only; to-dos load after the page. Bound: ~30 + margin.
    for i in range(1, 3):
        Character.objects.create(
            club=club,
            owner=membership,
            name=f"Char{i}",
            char_class="Fighter",
            species="Human",
        )

    with django_assert_max_num_queries(55):
        request = type("Request", (), {"club": club, "membership": membership})()
        all_characters_selector_context(request)
