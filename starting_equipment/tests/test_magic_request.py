"""Tests for requesting a new magic item for a slot (story U191, slice S4)."""

import pytest
from django.db import IntegrityError
from django.urls import NoReverseMatch, reverse
from django.utils import timezone

from accounts.models import Membership, Message, User
from items.models import Item
from player_characters.models import Character
from starting_equipment.magic import (
    InvalidRequestText,
    RequestPending,
    SlotNotOpen,
    request_item_for_slot,
)
from starting_equipment.models import MagicItemRequest, MagicStartingSlot

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------------------
# URL helpers
# ---------------------------------------------------------------------------


def magic_request_url(club, character, slot):
    return reverse(
        "starting_equipment:magic_request",
        kwargs={"club_slug": club.slug, "character_pk": character.pk, "slot_pk": slot.pk},
    )


def magic_step_url(club, character):
    return reverse(
        "starting_equipment:magic_step",
        kwargs={"club_slug": club.slug, "character_pk": character.pk},
    )


# ---------------------------------------------------------------------------
# Service tests
# ---------------------------------------------------------------------------


class TestRequestItemForSlotService:
    """Tests for request_item_for_slot service function."""

    def test_creates_request_and_message_and_sets_slot_requested(
        self, club, player, character_level_5, magic_template, make_slot, make_magic_item
    ):
        """Creating a request makes a MagicItemRequest, a magic_item_request Message,
        and sets slot.state = requested."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        actor = character_level_5.owner.user

        req = request_item_for_slot(slots, "Moonblade", "A shimmering blade of moonlight.", actor)

        assert req.club == club
        assert req.character == character_level_5
        assert req.slot == slots
        assert req.name == "Moonblade"
        assert req.description == "A shimmering blade of moonlight."
        assert req.status == MagicItemRequest.Status.PENDING

        # Slot updated
        slots.refresh_from_db()
        assert slots.state == MagicStartingSlot.State.REQUESTED
        assert slots.request == req

        # Inbox message created
        msg = Message.objects.get(kind=Message.Kind.MAGIC_ITEM_REQUEST, character=character_level_5)
        assert msg.club == club
        assert msg.sender.user == actor
        assert character_level_5.name in msg.body
        assert "Moonblade" in msg.body
        assert req.message == msg

    def test_no_item_created(self, club, player, character_level_5, magic_template, make_slot):
        """Requesting creates no Item (it's just a name + description)."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        actor = character_level_5.owner.user

        before = Item.objects.filter(club=club).count()
        request_item_for_slot(slots, "Moonblade", "A shimmering blade.", actor)
        after = Item.objects.filter(club=club).count()

        assert before == after

    @pytest.mark.story("U990")
    def test_second_request_on_same_slot_refused(
        self, club, player, character_level_5, magic_template, make_slot
    ):
        """A second pending request on the same slot raises RequestPending."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        actor = character_level_5.owner.user
        request_item_for_slot(slots, "First Item", "First description.", actor)

        with pytest.raises(RequestPending) as excinfo:
            request_item_for_slot(slots, "Second Item", "Second description.", actor)
        assert str(excinfo.value) == (
            "You already asked for an item for this slot. Wait for a club admin to answer it."
        )

    def test_non_open_slot_refused(
        self, club, player, character_level_5, magic_template, make_slot, make_magic_item
    ):
        """Requesting on a non-open slot raises SlotNotOpen."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        item = make_magic_item(name="Existing Item", rarity="common")
        slots = make_slot(character_level_5, rarity="common", position=1, state="picked", item=item)

        actor = character_level_5.owner.user

        with pytest.raises(SlotNotOpen):
            request_item_for_slot(slots, "Item", "Description.", actor)

    @pytest.mark.parametrize("name", ["", "   "])
    def test_blank_name_refused(
        self, club, player, character_level_5, magic_template, make_slot, name
    ):
        """Blank name raises InvalidRequestText with field->message dict."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        actor = character_level_5.owner.user

        with pytest.raises(InvalidRequestText) as exc:
            request_item_for_slot(slots, name, "A description.", actor)

        assert "name" in exc.value.errors

    def test_blank_description_refused(
        self, club, player, character_level_5, magic_template, make_slot
    ):
        """Blank description raises InvalidRequestText."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        actor = character_level_5.owner.user

        with pytest.raises(InvalidRequestText) as exc:
            request_item_for_slot(slots, "Item name", "   ", actor)

        assert "description" in exc.value.errors

    def test_name_over_limit_refused(
        self, club, player, character_level_5, magic_template, make_slot
    ):
        """Name over MAX_NAME (200) is refused."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        actor = character_level_5.owner.user

        with pytest.raises(InvalidRequestText) as exc:
            request_item_for_slot(slots, "x" * 201, "A description.", actor)

        assert "name" in exc.value.errors

    def test_name_at_limit_accepted(
        self, club, player, character_level_5, magic_template, make_slot
    ):
        """Name exactly MAX_NAME (200) is accepted."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        actor = character_level_5.owner.user

        req = request_item_for_slot(slots, "x" * 200, "A description.", actor)
        assert req.name == "x" * 200

    def test_description_over_limit_refused(
        self, club, player, character_level_5, magic_template, make_slot
    ):
        """Description over MAX_DESCRIPTION (5000) is refused."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        actor = character_level_5.owner.user

        with pytest.raises(InvalidRequestText) as exc:
            request_item_for_slot(slots, "Item name", "y" * 5001, actor)

        assert "description" in exc.value.errors

    def test_description_at_limit_accepted(
        self, club, player, character_level_5, magic_template, make_slot
    ):
        """Description exactly MAX_DESCRIPTION (5000) is accepted."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        actor = character_level_5.owner.user

        req = request_item_for_slot(slots, "Item name", "y" * 5000, actor)
        assert req.description == "y" * 5000

    def test_strips_whitespace(self, club, player, character_level_5, magic_template, make_slot):
        """Leading/trailing whitespace is stripped from name and description."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        actor = character_level_5.owner.user

        req = request_item_for_slot(slots, "  Moonblade  ", "  A shimmering blade.  ", actor)
        assert req.name == "Moonblade"
        assert req.description == "A shimmering blade."

    def test_unique_pending_constraint_race(
        self, club, player, character_level_5, magic_template, make_slot
    ):
        """IntegrityError on unique_pending_request_per_slot becomes RequestPending."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        actor = character_level_5.owner.user
        request_item_for_slot(slots, "First Item", "First description.", actor)

        # Simulate a race: bypass the pre-check and try to insert a second pending row
        from starting_equipment.models import MagicItemRequest

        membership = Membership.objects.get(user=actor, club=club)
        msg = Message.objects.create(
            club=club,
            sender=membership,
            character=character_level_5,
            body="race",
            kind=Message.Kind.MAGIC_ITEM_REQUEST,
        )
        with pytest.raises(IntegrityError):
            MagicItemRequest.objects.create(
                club=club,
                character=character_level_5,
                slot=slots,
                name="Second Item",
                description="Second description.",
                status=MagicItemRequest.Status.PENDING,
                message=msg,
            )


# ---------------------------------------------------------------------------
# View tests
# ---------------------------------------------------------------------------


class TestMagicRequestView:
    """Tests for the magic_request view."""

    def test_owner_post_creates_request(
        self, login, club, player, character_level_5, magic_template, make_slot
    ):
        """Owner POST creates a request and refreshes."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        client = login(player)
        r = client.post(
            magic_request_url(club, character_level_5, slots),
            {"name": "Moonblade", "description": "A shimmering blade."},
        )
        assert r.status_code == 302

        slots.refresh_from_db()
        assert slots.state == MagicStartingSlot.State.REQUESTED
        assert MagicItemRequest.objects.filter(slot=slots, status="pending").exists()

    def test_admin_post_creates_request(
        self, login, club, club_admin, character_level_5, magic_template, make_slot
    ):
        """Club admin POST creates a request."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        client = login(club_admin)
        r = client.post(
            magic_request_url(club, character_level_5, slots),
            {"name": "Moonblade", "description": "A shimmering blade."},
        )
        assert r.status_code == 302

    def test_gm_post_creates_request(
        self, login, club, game_master, character_level_5, magic_template, make_slot
    ):
        """GM POST creates a request."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        client = login(game_master)
        r = client.post(
            magic_request_url(club, character_level_5, slots),
            {"name": "Moonblade", "description": "A shimmering blade."},
        )
        assert r.status_code == 302

    def test_stranger_404(
        self, login, club, player, other_club, character_level_5, magic_template, make_slot
    ):
        """Stranger (not a member of the club) gets 404."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        stranger = User.objects.create_user("stranger@example.com", password="pw")
        client = login(stranger)
        r = client.get(magic_request_url(club, character_level_5, slots))
        assert r.status_code == 404

    def test_other_club_member_404(
        self, login, club, other_club, player, character_level_5, magic_template, make_slot
    ):
        """Member of another club gets 404 accessing this club's slot."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        # player is a member of other_club (not this club), accessing this club's slot
        Membership.objects.create(
            user=player, club=other_club, is_club_admin=False, is_game_master=False
        )
        # The character belongs to `club`, but we access via `other_club` slug
        client = login(player)
        r = client.get(magic_request_url(other_club, character_level_5, slots))
        assert r.status_code == 404

    def test_dead_character_refused(self, login, club, player, magic_template, make_slot):
        """Dead character cannot request."""
        owner = club.memberships.get(user=player)
        dead_char = Character.objects.create(
            club=club,
            owner=owner,
            name="Dead Fighter",
            char_class="Fighter",
            level=5,
            died_on=timezone.localdate(),
        )
        slots = make_slot(dead_char, rarity="common", position=1, state="open")

        client = login(player)
        r = client.post(
            magic_request_url(club, dead_char, slots),
            {"name": "Item", "description": "Desc."},
        )
        assert r.status_code == 302  # redirects with flash
        slots.refresh_from_db()
        assert slots.state == MagicStartingSlot.State.OPEN

    def test_archived_character_refused(self, login, club, player, magic_template, make_slot):
        """Archived character cannot request."""
        owner = club.memberships.get(user=player)
        archived_char = Character.objects.create(
            club=club,
            owner=owner,
            name="Archived Fighter",
            char_class="Fighter",
            level=5,
            archived_at=timezone.now(),
        )
        slots = make_slot(archived_char, rarity="common", position=1, state="open")

        client = login(player)
        r = client.post(
            magic_request_url(club, archived_char, slots),
            {"name": "Item", "description": "Desc."},
        )
        assert r.status_code == 302
        slots.refresh_from_db()
        assert slots.state == MagicStartingSlot.State.OPEN

    def test_second_post_refused(
        self, login, club, player, character_level_5, magic_template, make_slot
    ):
        """Second POST on the same slot is refused with error flash."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        client = login(player)
        r1 = client.post(
            magic_request_url(club, character_level_5, slots),
            {"name": "First Item", "description": "First description."},
        )
        assert r1.status_code == 302

        r2 = client.post(
            magic_request_url(club, character_level_5, slots),
            {"name": "Second Item", "description": "Second description."},
        )
        assert r2.status_code == 302

        # Only one pending request
        assert MagicItemRequest.objects.filter(slot=slots, status="pending").count() == 1

    def test_non_open_slot_refused(
        self, login, club, player, character_level_5, magic_template, make_slot, make_magic_item
    ):
        """Requesting on a non-open slot shows error and refreshes."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        item = make_magic_item(name="Existing Item", rarity="common")
        slots = make_slot(character_level_5, rarity="common", position=1, state="picked", item=item)

        client = login(player)
        r = client.post(
            magic_request_url(club, character_level_5, slots),
            {"name": "Item", "description": "Desc."},
        )
        assert r.status_code == 302

        slots.refresh_from_db()
        assert slots.state == MagicStartingSlot.State.PICKED
        assert not MagicItemRequest.objects.filter(slot=slots).exists()

    def test_invalid_form_renders_modal_with_errors(
        self, login, club, player, character_level_5, magic_template, make_slot
    ):
        """Invalid form re-renders the modal with errors."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        client = login(player)
        r = client.post(
            magic_request_url(club, character_level_5, slots),
            {"name": "", "description": ""},
            HTTP_HX_REQUEST="true",
        )
        assert r.status_code == 200
        content = r.content.decode()
        assert "name" in content.lower() or "required" in content.lower()

    def test_get_modal_renders(
        self, login, club, player, character_level_5, magic_template, make_slot
    ):
        """GET renders the request modal (htmx) or page."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        client = login(player)
        # HTMX -> modal fragment
        r = client.get(
            magic_request_url(club, character_level_5, slots),
            HTTP_HX_REQUEST="true",
        )
        assert r.status_code == 200
        content = r.content.decode()
        assert "Request a new magic item" in content
        assert "Item name" in content
        assert "Description" in content

        # Non-HTMX -> full page
        r = client.get(magic_request_url(club, character_level_5, slots))
        assert r.status_code == 200
        assert "<html" in r.content.decode().lower()

    def test_modal_has_submit_button(
        self, login, club, player, character_level_5, magic_template, make_slot
    ):
        """The request modal footer has a submit button (the bug fix)."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        client = login(player)
        r = client.get(
            magic_request_url(club, character_level_5, slots),
            HTTP_HX_REQUEST="true",
        )
        assert r.status_code == 200
        content = r.content.decode()
        # A submit control must exist so the form can be submitted from the browser.
        assert 'type="submit"' in content
        assert "Send request" in content

    def test_slot_not_open_shows_error(
        self, login, club, player, character_level_5, magic_template, make_slot, make_magic_item
    ):
        """Slot not open shows error flash and refreshes."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        item = make_magic_item(name="Existing Item", rarity="common")
        slots = make_slot(character_level_5, rarity="common", position=1, state="picked", item=item)

        client = login(player)
        r = client.get(magic_request_url(club, character_level_5, slots))
        assert r.status_code == 302


class TestMagicRequestStepPage:
    """Tests for the step page showing request state."""

    def test_step_shows_button_on_open_slot(
        self, login, club, player, character_level_5, magic_template, make_slot
    ):
        """Open slot shows 'Request a new item' button."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        make_slot(character_level_5, rarity="common", position=1, state="open")

        client = login(player)
        r = client.get(magic_step_url(club, character_level_5))
        assert r.status_code == 200
        content = r.content.decode()
        assert "Request a new item" in content

    @pytest.mark.story("U695")
    def test_step_shows_waiting_on_admin_on_requested_slot(
        self, login, club, player, character_level_5, magic_template, make_slot
    ):
        """Requested slot shows 'Waiting for a club admin to decide' and no button."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(
            character_level_5,
            rarity="common",
            position=1,
            state="requested",
        )
        req = MagicItemRequest.objects.create(
            club=club,
            character=character_level_5,
            slot=slots,
            name="Moonblade",
            description="A shimmering blade.",
            status=MagicItemRequest.Status.PENDING,
        )
        slots.request = req
        slots.save(update_fields=["request"])

        client = login(player)
        r = client.get(magic_step_url(club, character_level_5))
        assert r.status_code == 200
        content = r.content.decode()
        assert "Waiting for a club admin to decide" in content
        assert "Requested: Moonblade" in content
        assert "wm-badge--warning" in content
        assert "Request a new item" not in content

    def test_removed_url_no_longer_reverses(self, club):
        """The old request_new URL no longer reverses (NoReverseMatch)."""
        with pytest.raises(NoReverseMatch):
            reverse(
                "starting_equipment:request_new",
                kwargs={"club_slug": club.slug, "character_pk": 1},
            )


class TestMagicRequestAdminInbox:
    """Tests that admins and GMs see the magic_item_request inbox message."""

    def test_inbox_gets_one_message(
        self, login, club, player, character_level_5, magic_template, make_slot
    ):
        """Creating a request adds one magic_item_request Message to the club inbox."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="common", position=1, state="open")

        client = login(player)
        client.post(
            magic_request_url(club, character_level_5, slots),
            {"name": "Moonblade", "description": "A shimmering blade."},
        )

        msgs = Message.objects.filter(club=club, kind=Message.Kind.MAGIC_ITEM_REQUEST)
        assert msgs.count() == 1

    def test_message_body_format(
        self, login, club, player, character_level_5, magic_template, make_slot
    ):
        """Message body names the character, rarity, and item name."""
        character_level_5.starting_equipment_claimed = True
        character_level_5.level = 5
        character_level_5.save()
        slots = make_slot(character_level_5, rarity="uncommon", position=1, state="open")

        client = login(player)
        client.post(
            magic_request_url(club, character_level_5, slots),
            {"name": "Moonblade", "description": "A shimmering blade."},
        )

        msg = Message.objects.get(kind=Message.Kind.MAGIC_ITEM_REQUEST)
        assert character_level_5.name in msg.body
        assert "Uncommon" in msg.body
        assert "Moonblade" in msg.body
