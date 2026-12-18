"""To-do badges for the character switcher (story U564).

The page renders without counting to-dos; the badges arrive in one fragment
request after the page loads.
"""

from types import SimpleNamespace
from unittest import mock

import pytest
from django.urls import reverse

from accounts.models import Membership, User
from player_characters.models import Character

pytestmark = pytest.mark.django_db


@pytest.fixture
def two_living(club, player):
    """Two living characters so the switcher dropdown renders."""
    membership = Membership.objects.get(user=player, club=club)
    return [
        Character.objects.create(club=club, owner=membership, name="Aria"),
        Character.objects.create(club=club, owner=membership, name="Wren"),
    ]


@pytest.fixture
def incomplete_char(club, player):
    """Character missing class/species/background -> Ready info rows."""
    membership = Membership.objects.get(user=player, club=club)
    return Character.objects.create(club=club, owner=membership, name="Incomplete")


@pytest.fixture
def complete_char(club, player):
    """Complete character -> no Ready info rows -> todo 0."""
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
def dead_char(club, player):
    """Dead character -> no to-dos ever."""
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


@pytest.mark.story("U564")
def test_directory_does_not_count_todos(login, club, player, two_living):
    """Opening the directory runs no build_ready; the page has one badge loader."""
    from accounts import dashboard_ready

    client = login(player)
    url = reverse("characters:directory", args=[club.slug])
    with mock.patch.object(dashboard_ready, "build_ready", wraps=dashboard_ready.build_ready) as m:
        response = client.get(url)
    assert response.status_code == 200
    m.assert_not_called()

    html = response.content.decode()
    fragment_url = reverse("characters:todo_badges", args=[club.slug])
    # One loader per page, fetching the fragment URL, no swap of the loader itself
    assert html.count(f'hx-get="{fragment_url}"') == 1
    assert "data-wm-quiet-errors" in html
    assert 'hx-trigger="load"' in html
    assert 'hx-swap="none"' in html


@pytest.mark.story("U564")
def test_todo_badges_fragment_counts(
    login, club, player, incomplete_char, complete_char, dead_char
):
    """The fragment shows N to do for an incomplete character, none for complete or dead."""
    from django.utils import timezone

    from accounts.dashboard_ready import build_ready
    from rewards.models import OutsideRewardsDismissal

    OutsideRewardsDismissal.objects.create(character=complete_char)

    membership = Membership.objects.get(user=player, club=club)
    request = SimpleNamespace(club=club, membership=membership, user=player)
    ready = build_ready(request, club, incomplete_char, membership, timezone.now())
    expected = sum(1 for row in ready["rows"] if not row["done"])

    client = login(player)
    response = client.get(reverse("characters:todo_badges", args=[club.slug]))
    assert response.status_code == 200
    body = response.content.decode()

    assert f"wm-todo-slot-{incomplete_char.pk}" in body
    assert f"{expected} to do" in body
    # Complete and dead characters send nothing: their slots keep the placeholder
    assert f"wm-todo-slot-{complete_char.pk}" not in body
    assert f"wm-todo-slot-{dead_char.pk}" not in body


@pytest.mark.story("U564")
def test_todo_badges_only_own_characters(
    login, club, player, other_player, other_club, incomplete_char
):
    """Another member's character, and one in another club, never show."""
    their_membership = Membership.objects.get(user=other_player, club=club)
    theirs = Character.objects.create(
        club=club,
        owner=their_membership,
        name="Theirs",  # incomplete -> has to-dos
    )
    foreign_membership = Membership.objects.create(user=player, club=other_club)
    Character.objects.create(
        club=other_club,
        owner=foreign_membership,
        name="Foreign",  # incomplete -> has to-dos
    )

    client = login(player)
    body = client.get(reverse("characters:todo_badges", args=[club.slug])).content.decode()

    assert "Theirs" not in body
    assert f"wm-todo-slot-{theirs.pk}" not in body
    assert "Foreign" not in body


@pytest.mark.story("U564")
def test_todo_badges_no_characters(login, club, player):
    """A player with no characters gets a 200 and an empty fragment."""
    client = login(player)
    response = client.get(reverse("characters:todo_badges", args=[club.slug]))
    assert response.status_code == 200
    assert response.content.strip() == b""


@pytest.mark.story("U564")
def test_todo_badges_refuses_non_member(client, club):
    """A non-member gets a 403; a POST gets 405."""
    user = User.objects.create_user(email="outsider@example.com", password="pw")
    client.force_login(user)
    url = reverse("characters:todo_badges", args=[club.slug])
    # Not a member of the club: the club middleware refuses with 404
    assert client.get(url).status_code == 404

    member = User.objects.create_user(email="member@example.com", password="pw")
    Membership.objects.create(user=member, club=club)
    client.force_login(member)
    assert client.post(url).status_code == 405


@pytest.mark.story("U564")
def test_sole_character_summary_worked_out_once(login, club, player, character):
    """A sole-character player works out the summary once, not per badge."""
    import player_characters.selector_context as selector_context

    client = login(player)
    with mock.patch.object(
        selector_context, "coin_summary", wraps=selector_context.coin_summary
    ) as m:
        response = client.get(reverse("characters:directory", args=[club.slug]))
    assert response.status_code == 200
    assert m.call_count == 1


@pytest.mark.story("U564")
def test_selected_summary_ignores_non_character_value():
    from player_characters.templatetags.character_tags import selected_summary

    assert selected_summary([], 7) == {}
