"""Tests for PlayerNotice: creation, dismiss, pruning, and text content (U163, P27)."""

from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from items.models import Item
from ledger.services import Line
from player_characters.models import Character
from player_items.models import PlayerItem, PlayerNotice
from player_items.notices import (
    award_text,
    decision_text,
    join_names,
    notify_award,
    notify_decision,
    points_text,
)
from player_items.resolve import Target, resolve

pytestmark = [pytest.mark.story("U163"), pytest.mark.django_db]


# --- helpers -------------------------------------------------------------


def make_entry(club, character, name="Potion", quantity=1):
    return PlayerItem.objects.create(
        club=club, character=character, name=name, quantity=quantity, review="open"
    )


def other_character(club, other_player):
    owner = club.memberships.get(user=other_player)
    return Character.objects.create(club=club, owner=owner, name="Borin")


# --- notice text content -------------------------------------------------


def test_notice_names_old_and_new_item(club, character, club_admin):
    make_entry(club, character, "Potion", 2)
    item = Item.objects.create(club=club, name="Healing Potion", value_cp=0)
    entries = PlayerItem.objects.for_club(club).filter(name_key="potion")
    resolve(club, entries, Target(item=item), club_admin, mode="promote")

    notice = PlayerNotice.objects.for_club(club).get()
    assert 'Item "Potion"' in notice.text
    assert 'to "Healing Potion"' in notice.text


def test_notice_includes_value_when_visible(club, character, club_admin):
    make_entry(club, character, "Potion", 2)
    item = Item.objects.create(club=club, name="Healing Potion", value_cp=5000)
    entries = PlayerItem.objects.for_club(club).filter(name_key="potion")
    resolve(club, entries, Target(item=item), club_admin, mode="promote")

    notice = PlayerNotice.objects.for_club(club).get()
    assert "(value: 50 gp)" in notice.text


def test_notice_omits_value_when_not_visible(club, character, club_admin):
    make_entry(club, character, "Potion", 2)
    item = Item.objects.create(club=club, name="Healing Potion", value_cp=0)
    entries = PlayerItem.objects.for_club(club).filter(name_key="potion")
    resolve(club, entries, Target(item=item), club_admin, mode="promote")

    notice = PlayerNotice.objects.for_club(club).get()
    assert "(value:" not in notice.text


# --- one notice per holder ----------------------------------------------


def test_one_notice_per_holder_merge(club, character, other_player, club_admin):
    character_b = other_character(club, other_player)
    make_entry(club, character, "Potion", 2)
    make_entry(club, character_b, "potion", 3)  # same name_key, other holder
    item = Item.objects.create(club=club, name="Healing Potion")
    entries = PlayerItem.objects.for_club(club).filter(name_key="potion")
    resolve(club, entries, Target(item=item), club_admin, mode="merge")

    notices = PlayerNotice.objects.for_club(club).filter(kind="item_merged")
    assert notices.count() == 2  # one per holder
    assert set(notices.values_list("membership", flat=True)) == {
        character.owner_id,
        character_b.owner_id,
    }


def test_one_notice_per_holder_match(club, character, other_player, club_admin):
    character_b = other_character(club, other_player)
    make_entry(club, character, "Potion", 2)
    make_entry(club, character_b, "potion", 3)
    item = Item.objects.create(club=club, name="Healing Potion", value_cp=200)
    entries = PlayerItem.objects.for_club(club).filter(name_key="potion")
    resolve(club, entries, Target(item=item), club_admin, mode="match")

    notices = PlayerNotice.objects.for_club(club).filter(kind="item_matched")
    assert notices.count() == 2  # one per holder
    for notice in notices:
        assert "(value: 2 gp)" in notice.text


# --- pruning -------------------------------------------------------------


def test_prune_notices_deletes_older_than_30_days(club, player):
    owner = club.memberships.get(user=player)
    character = Character.objects.create(club=club, owner=owner, name="Aria")

    recent = PlayerNotice.objects.create(
        membership=owner,
        club=club,
        character=character,
        kind=PlayerNotice.Kind.ITEM_PROMOTED,
        text="Recent notice.",
    )
    old = PlayerNotice.objects.create(
        membership=owner,
        club=club,
        character=character,
        kind=PlayerNotice.Kind.ITEM_PROMOTED,
        text="Old notice.",
    )
    PlayerNotice.objects.filter(pk=old.pk).update(created=timezone.now() - timedelta(days=31))

    call_command("prune_notices")

    assert PlayerNotice.objects.filter(pk=recent.pk).exists()
    assert not PlayerNotice.objects.filter(pk=old.pk).exists()


def test_prune_notices_keeps_notices_under_30_days(club, player):
    owner = club.memberships.get(user=player)
    character = Character.objects.create(club=club, owner=owner, name="Aria")
    notice = PlayerNotice.objects.create(
        membership=owner,
        club=club,
        character=character,
        kind=PlayerNotice.Kind.ITEM_PROMOTED,
        text="Fresh notice.",
    )
    PlayerNotice.objects.filter(pk=notice.pk).update(
        created=timezone.now() - timedelta(days=29, hours=23)
    )

    call_command("prune_notices")

    assert PlayerNotice.objects.filter(pk=notice.pk).exists()


def test_prune_notices_logs_deleted_count(club, player, capsys):
    owner = club.memberships.get(user=player)
    character = Character.objects.create(club=club, owner=owner, name="Aria")
    for _ in range(2):
        notice = PlayerNotice.objects.create(
            membership=owner,
            club=club,
            character=character,
            kind=PlayerNotice.Kind.ITEM_PROMOTED,
            text="Old notice.",
        )
        PlayerNotice.objects.filter(pk=notice.pk).update(
            created=timezone.now() - timedelta(days=31)
        )

    call_command("prune_notices")

    assert "Pruned 2 notice(s)" in capsys.readouterr().out


# --- decision_text ------------------------------------------------------------


def test_decision_text_singular_point(club, player):
    text = decision_text("1 downtime point", ["Borin"], "approved")
    assert text == "Your request for 1 downtime point for Borin was approved."


def test_decision_text_plural_points(club, player):
    text = decision_text("3 downtime points", ["Borin", "Pip"], "declined")
    assert text == "Your request for 3 downtime points for Borin and Pip was declined."


def test_decision_text_three_names(club, player):
    text = decision_text("1 downtime point", ["Borin", "Pip", "Tym"], "approved")
    assert text == "Your request for 1 downtime point for Borin, Pip and Tym was approved."


def test_decision_text_with_note(club, player):
    text = decision_text("1 downtime point", ["Borin"], "approved", note="Well played")
    assert (
        text
        == "Your request for 1 downtime point for Borin was approved. Game master note: Well played"
    )


def test_decision_text_no_names(club, player):
    text = decision_text("1 downtime point", [], "declined")
    assert text == "Your request for 1 downtime point was declined."


# --- join_names ------------------------------------------------------------


def test_join_names_empty():
    assert join_names([]) == ""


def test_join_names_one():
    assert join_names(["Aria"]) == "Aria"


def test_join_names_two():
    assert join_names(["Aria", "Borin"]) == "Aria and Borin"


def test_join_names_three():
    assert join_names(["Aria", "Borin", "Pip"]) == "Aria, Borin and Pip"


def test_join_names_four():
    assert join_names(["Aria", "Borin", "Pip", "Tym"]) == "Aria, Borin, Pip and Tym"


# --- notify_decision ----------------------------------------------------------


def test_notify_decision_creates_generic_notice(club, player, character):
    owner = club.memberships.get(user=player)
    notice = notify_decision(owner, character, "Your request was approved.")
    assert notice.membership == owner
    assert notice.club == club
    assert notice.character == character
    assert notice.kind == PlayerNotice.Kind.GENERIC
    assert notice.text == "Your request was approved."
    assert notice.dismissed_at is None


def test_notify_decision_without_character(club, player):
    owner = club.memberships.get(user=player)
    notice = notify_decision(owner, None, "Your request was declined.")
    assert notice.character is None
    assert notice.kind == PlayerNotice.Kind.GENERIC


def test_notify_decision_dismiss(club, player, character):
    owner = club.memberships.get(user=player)
    notice = PlayerNotice.objects.create(
        membership=owner,
        club=club,
        character=character,
        kind=PlayerNotice.Kind.GENERIC,
        text="Your request was approved.",
    )
    notice.dismiss()
    notice.refresh_from_db()
    assert notice.dismissed_at is not None


# --- award_text (P27) --------------------------------------------------------


def test_award_text_coins_and_items(club, character, game_master):
    item = Item.objects.create(club=club, name="Healing potion", value_cp=0)
    lines = [
        Line(coins=5000),  # 50 gp
        Line(item=item, quantity=2),
    ]
    text = award_text(game_master, character, lines, "The Sunless Cellar")
    assert text == "GM awarded Aria 50 gp, 2 x Healing potion (The Sunless Cellar)."


def test_award_text_no_note(club, character, game_master):
    item = Item.objects.create(club=club, name="Healing potion", value_cp=0)
    lines = [
        Line(coins=5000),
        Line(item=item, quantity=2),
    ]
    text = award_text(game_master, character, lines, "")
    assert text == "GM awarded Aria 50 gp, 2 x Healing potion."


def test_award_text_qty_one_shows_bare_name(club, character, game_master):
    item = Item.objects.create(club=club, name="Healing potion", value_cp=0)
    lines = [Line(item=item, quantity=1)]
    text = award_text(game_master, character, lines, "note")
    assert text == "GM awarded Aria Healing potion (note)."


def test_award_text_only_gains(club, character, game_master):
    item = Item.objects.create(club=club, name="Healing potion", value_cp=0)
    lines = [
        Line(coins=5000),
        Line(item=item, quantity=-1),  # take, should be ignored
        Line(coins=-1000),  # take, should be ignored
    ]
    text = award_text(game_master, character, lines, "note")
    assert text == "GM awarded Aria 50 gp (note)."


def test_award_text_no_gains_returns_empty(club, character, game_master):
    item = Item.objects.create(club=club, name="Healing potion", value_cp=0)
    lines = [
        Line(item=item, quantity=-1),
        Line(coins=-1000),
    ]
    text = award_text(game_master, character, lines, "note")
    assert text == ""


def test_award_text_strips_trailing_period_from_note(club, character, game_master):
    item = Item.objects.create(club=club, name="Healing potion", value_cp=0)
    lines = [Line(item=item, quantity=1)]
    text = award_text(game_master, character, lines, "Note with period.")
    assert text == "GM awarded Aria Healing potion (Note with period)."


# --- points_text (P27) -------------------------------------------------------


def test_points_text_singular(club, character, game_master):
    text = points_text(game_master, character, 1, "The Sunless Cellar")
    assert text == "GM awarded Aria 1 downtime point (The Sunless Cellar)."


def test_points_text_plural(club, character, game_master):
    text = points_text(game_master, character, 3, "The Sunless Cellar")
    assert text == "GM awarded Aria 3 downtime points (The Sunless Cellar)."


def test_points_text_no_note(club, character, game_master):
    text = points_text(game_master, character, 2, "")
    assert text == "GM awarded Aria 2 downtime points."


def test_points_text_strips_trailing_period_from_note(club, character, game_master):
    text = points_text(game_master, character, 2, "Note with period.")
    assert text == "GM awarded Aria 2 downtime points (Note with period)."


# --- notify_award (P27) ------------------------------------------------------


def test_notify_award_creates_notice(club, player, character, game_master):
    owner = club.memberships.get(user=player)
    notice = notify_award(game_master, character, "GM awarded Aria 50 gp.")
    assert notice is not None
    assert notice.membership == owner
    assert notice.character == character
    assert notice.kind == PlayerNotice.Kind.GENERIC
    assert notice.text == "GM awarded Aria 50 gp."


def test_notify_award_skips_when_text_empty(club, character, game_master):
    notice = notify_award(game_master, character, "")
    assert notice is None


def test_notify_award_skips_when_no_owner():
    # Character model requires owner (NOT NULL), so this scenario is not possible.
    # The notify_award function handles owner=None gracefully but we cannot create
    # such a character in tests. Skipped.
    pytest.skip("Character model requires owner field")


def test_notify_award_skips_when_actor_is_owner(club, game_master):
    # Create a character owned by game_master
    owner = club.memberships.get(user=game_master)
    character = Character.objects.create(club=club, owner=owner, name="GM Char")
    notice = notify_award(game_master, character, "Some text")
    assert notice is None


def test_notify_award_skips_when_other_user_is_owner(club, character, other_player, game_master):
    other = club.memberships.get(user=other_player)
    character.owner = other
    character.save()
    notice = notify_award(game_master, character, "Some text")
    assert notice is not None
    assert notice.membership == other


# --- P27 story marker for new tests ------------------------------------------
pytestmark = [pytest.mark.story("P27"), pytest.mark.django_db] + pytestmark
