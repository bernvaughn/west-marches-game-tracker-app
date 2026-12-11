"""Unit tests for agent_access/similar_names.py and integration with validate,
propose tools, and admin pages."""

from decimal import Decimal

import pytest
from django.test import TestCase
from django.test.client import Client
from django.urls import reverse

from accounts.models import Club, Membership, User
from agent_access.mcp.server import AgentContext
from agent_access.mcp.tools_bundles import propose_bundle
from agent_access.mcp.tools_items import propose_item, propose_item_update
from agent_access.models import ProposedChange
from agent_access.services.validate import validate_proposal
from agent_access.similar_names import (
    find_similar_item_names,
    format_similar_warning,
    normalize_words,
)
from agent_access.tokens import create_token
from items.models import Item

pytestmark = pytest.mark.django_db


def make_item(club, name="Test Item", retired=False):
    """Helper to create an item in a club."""
    return Item.objects.create(
        club=club,
        name=name,
        weight_hundredth_lb=int(Decimal("1.00") * 100),
        retired=retired,
    )


def make_connection(club, user):
    """Create an agent connection for a user in a club."""
    connection, _secret = create_token(user, club, "Test agent")
    return connection


def make_proposed_change(
    club,
    connection,
    kind,
    payload,
    status=ProposedChange.Status.PENDING,
    parent=None,
    temp_id="",
    target_id=None,
):
    """Helper to create a ProposedChange in a club."""
    return ProposedChange.objects.create(
        club=club,
        connection=connection,
        kind=kind,
        payload=payload,
        status=status,
        parent=parent,
        temp_id=temp_id,
        target_id=target_id,
    )


def make_ctx(club, user):
    """Create an AgentContext for calling MCP tools directly."""
    connection = make_connection(club, user)
    return AgentContext(connection=connection, user=user, club=connection.club)


class NormalizeWordsTests(TestCase):
    """Tests for normalize_words()."""

    def test_casefold(self):
        self.assertEqual(normalize_words("Hooded Lantern"), frozenset({"hooded", "lantern"}))

    def test_brackets_dropped(self):
        self.assertEqual(
            normalize_words("Hempen rope (50 ft)"),
            frozenset({"hempen", "rope"}),
        )

    def test_punctuation_split(self):
        self.assertEqual(
            normalize_words("Lantern, Hooded"),
            frozenset({"lantern", "hooded"}),
        )

    def test_plural_singular(self):
        self.assertEqual(normalize_words("Torches"), frozenset({"torch"}))
        self.assertEqual(normalize_words("Cities"), frozenset({"city"}))
        self.assertEqual(normalize_words("Boxes"), frozenset({"box"}))
        self.assertEqual(normalize_words("Watches"), frozenset({"watch"}))

    def test_trailing_s_not_ss(self):
        self.assertEqual(normalize_words("glass"), frozenset({"glass"}))

    def test_short_words_kept(self):
        self.assertEqual(normalize_words("us oil"), frozenset({"us", "oil"}))

    def test_word_order_lost(self):
        self.assertEqual(normalize_words("A B C"), frozenset({"c", "b", "a"}))


class FindSimilarTests(TestCase):
    """Tests for find_similar_item_names()."""

    def setUp(self):
        self.user = User.objects.create_user("gm@example.com", password="pw", display_name="GM")
        self.club = Club.objects.create(name="Club A", slug="club-a")
        Membership.objects.create(user=self.user, club=self.club, is_game_master=True)
        self.connection = make_connection(self.club, self.user)

    def test_equal_sets_match(self):
        make_item(self.club, "Lantern, Hooded")
        matches = find_similar_item_names(self.club, "Hooded lantern")
        names = [m["name"] for m in matches]
        self.assertIn("Lantern, Hooded", names)
        self.assertEqual(matches[0]["item_id"], Item.objects.get(name="Lantern, Hooded").pk)

    def test_subset_match(self):
        make_item(self.club, "Hempen rope (50 ft)")
        matches = find_similar_item_names(self.club, "Rope")
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["name"], "Hempen rope (50 ft)")

    def test_no_match_for_different_words(self):
        make_item(self.club, "Ropewalk Token")
        matches = find_similar_item_names(self.club, "Rope")
        self.assertEqual(matches, [])

    def test_plural_match(self):
        make_item(self.club, "Torch")
        matches = find_similar_item_names(self.club, "Torches")
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["name"], "Torch")

    def test_case_insensitive(self):
        make_item(self.club, "Lantern")
        matches = find_similar_item_names(self.club, "lanterns")
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["name"], "Lantern")

    def test_punctuation_ignored(self):
        make_item(self.club, "Magic Sword")
        matches = find_similar_item_names(self.club, "Magic, Sword!")
        self.assertEqual(len(matches), 1)

    def test_cap_at_5_closest_first(self):
        for i in range(7):
            make_item(self.club, f"thing {i}")
        matches = find_similar_item_names(self.club, "thing")
        self.assertEqual(len(matches), 5)
        self.assertEqual(matches[0]["name"], "thing 0")
        self.assertEqual(matches[4]["name"], "thing 4")

    def test_retired_item_ignored(self):
        make_item(self.club, "Retired Thing", retired=True)
        matches = find_similar_item_names(self.club, "Retired Thing")
        self.assertEqual(matches, [])

    def test_other_club_ignored(self):
        other_club = Club.objects.create(name="Other Club", slug="other-club")
        other_user = User.objects.create_user("gm2@example.com", password="pw", display_name="GM2")
        Membership.objects.create(user=other_user, club=other_club, is_game_master=True)
        make_item(other_club, "Other Thing")
        make_item(self.club, "This Thing")
        matches = find_similar_item_names(self.club, "this things")
        names = [m["name"] for m in matches]
        self.assertNotIn("Other Thing", names)
        self.assertIn("This Thing", names)

    def test_non_pending_proposal_ignored(self):
        make_proposed_change(
            self.club,
            self.connection,
            "item_create",
            {"name": "Pending Approved Thing"},
            status=ProposedChange.Status.APPROVED,
        )
        matches = find_similar_item_names(self.club, "Pending Thing")
        self.assertEqual(matches, [])

    def test_rename_excludes_self(self):
        item = make_item(self.club, "Old Name")
        matches = find_similar_item_names(self.club, "Old Name", exclude_item_pk=item.pk)
        self.assertEqual(matches, [])

    def test_exact_active_name_not_repeated(self):
        make_item(self.club, "Exact Match")
        matches = find_similar_item_names(self.club, "Exact Match")
        self.assertEqual(matches, [])


class FormatWarningTests(TestCase):
    """Tests for format_similar_warning()."""

    def test_format(self):
        matches = [
            {"name": "Lantern, Hooded", "item_id": 12, "proposed_change_id": None, "score": 1.0},
            {"name": "Hooded lantern", "item_id": None, "proposed_change_id": 40, "score": 0.8},
        ]
        warning = format_similar_warning(matches)
        self.assertIn("Similar item names (warning only)", warning)
        self.assertIn('"Lantern, Hooded" (item_id=12)', warning)
        self.assertIn('"Hooded lantern" (proposed_change_id=40)', warning)

    def test_empty(self):
        self.assertEqual(format_similar_warning([]), "")


class ValidateSimilarTests(TestCase):
    """Tests for similar items warning in validate()."""

    def setUp(self):
        self.user = User.objects.create_user("gm@example.com", password="pw", display_name="GM")
        self.club = Club.objects.create(name="Club A", slug="club-a")
        Membership.objects.create(user=self.user, club=self.club, is_game_master=True)
        self.connection = make_connection(self.club, self.user)
        make_item(self.club, "Lantern, Hooded")

    def test_item_create_warning(self):
        result = validate_proposal(self.connection, "item_create", {"name": "Hooded lantern"})
        self.assertTrue(result["valid"])
        self.assertIn("Similar item names", " ".join(result["warnings"]))
        self.assertIn("similar_items", result)
        self.assertEqual(len(result["similar_items"]), 1)
        self.assertEqual(result["similar_items"][0]["matches"][0]["name"], "Lantern, Hooded")

    def test_item_update_with_new_name_warning(self):
        make_item(self.club, "Old Lantern")
        make_item(self.club, "Lantern, Hooded")
        result = validate_proposal(
            self.connection,
            "item_update",
            {"name": "Old Lantern", "new_name": "Hooded lantern"},
        )
        self.assertTrue(result["valid"])
        self.assertIn("Similar item names", " ".join(result["warnings"]))

    def test_item_update_no_new_name_no_similar(self):
        make_item(self.club, "Old Lantern")
        result = validate_proposal(
            self.connection,
            "item_update",
            {"name": "Old Lantern", "description": "A lantern"},
        )
        self.assertTrue(result["valid"])
        self.assertEqual(result["similar_items"], [])

    def test_bundle_warning(self):
        make_item(self.club, "Lantern, Hooded")
        result = validate_proposal(
            self.connection,
            "bundle",
            {
                "children": [
                    {
                        "kind": "item_create",
                        "temp_id": "$rope",
                        "payload": {"name": "Hooded lantern"},
                    }
                ]
            },
        )
        self.assertTrue(result["valid"])
        self.assertIn("Similar item names", " ".join(result["warnings"]))
        self.assertIn("$rope", " ".join(result["warnings"]))
        self.assertEqual(len(result["similar_items"]), 1)
        self.assertEqual(result["similar_items"][0]["temp_id"], "$rope")

    def test_similar_never_blocks(self):
        make_item(self.club, "Blocked Name")
        result = validate_proposal(self.connection, "item_create", {"name": "Blocked"})
        self.assertTrue(result["valid"])
        self.assertIn("Similar item names", " ".join(result["warnings"]))


class ProposeItemSimilarTests(TestCase):
    """Tests for similar items in propose_item and propose_item_update."""

    def setUp(self):
        self.user = User.objects.create_user("gm@example.com", password="pw", display_name="GM")
        self.club = Club.objects.create(name="Club A", slug="club-a")
        Membership.objects.create(user=self.user, club=self.club, is_game_master=True)
        self.ctx = make_ctx(self.club, self.user)
        self.mcp_ctx = type(
            "MockMCPCtx", (), {"request_context": type("RC", (), {"request": None})()}
        )()

    def test_propose_item_has_warnings(self):
        make_item(self.club, "Lantern, Hooded")
        result = propose_item(self.ctx, self.mcp_ctx, "Hooded lantern", "desc")
        self.assertIn("warnings", result)
        self.assertIn("similar_items", result)
        self.assertIn("Similar item names", " ".join(result["warnings"]))

    def test_propose_item_no_match(self):
        make_item(self.club, "Completely Different Thing")
        result = propose_item(self.ctx, self.mcp_ctx, "Something Else", "desc")
        self.assertEqual(result["warnings"], [])
        self.assertEqual(result["similar_items"], [])

    def test_propose_item_update_with_new_name(self):
        make_item(self.club, "Old Item")
        make_item(self.club, "Lantern, Hooded")
        result = propose_item_update(
            self.ctx,
            self.mcp_ctx,
            name="Old Item",
            new_name="Hooded lantern",
        )
        self.assertIn("warnings", result)
        self.assertIn("similar_items", result)


class ProposeBundleSimilarTests(TestCase):
    """Tests for similar items in propose_bundle."""

    def setUp(self):
        self.user = User.objects.create_user("gm@example.com", password="pw", display_name="GM")
        self.club = Club.objects.create(name="Club A", slug="club-a")
        Membership.objects.create(user=self.user, club=self.club, is_game_master=True)
        self.ctx = make_ctx(self.club, self.user)
        self.mcp_ctx = type(
            "MockMCPCtx", (), {"request_context": type("RC", (), {"request": None})()}
        )()

    def test_propose_bundle_child_warning(self):
        make_item(self.club, "Lantern, Hooded")
        result = propose_bundle(
            self.ctx,
            self.mcp_ctx,
            items=[
                {
                    "temp_id": "$item1",
                    "name": "Hooded lantern",
                }
            ],
        )
        self.assertIn("warnings", result)
        self.assertIn("similar_items", result)
        self.assertTrue(any("Lantern, Hooded" in w for w in result["warnings"]))


class AdminPageSimilarTests(TestCase):
    """Tests for similar items on admin review pages."""

    def setUp(self):
        self.user = User.objects.create_user("gm@example.com", password="pw", display_name="GM")
        self.club = Club.objects.create(name="Club A", slug="club-a")
        Membership.objects.create(user=self.user, club=self.club, is_club_admin=True)
        self.connection = make_connection(self.club, self.user)
        self.client = Client()
        self.client.force_login(self.user)

    def test_change_detail_shows_warning(self):
        make_item(self.club, "Lantern, Hooded")
        change = make_proposed_change(
            self.club,
            self.connection,
            "item_create",
            {"name": "Hooded lantern"},
        )
        url = reverse("agent_access:change_detail", args=[self.club.slug, change.pk])
        response = self.client.get(url)
        self.assertContains(response, "Similar item names")

    def test_bundle_detail_shows_warning(self):
        make_item(self.club, "Lantern, Hooded")
        parent = make_proposed_change(
            self.club,
            self.connection,
            "bundle",
            {},
        )
        make_proposed_change(
            self.club,
            self.connection,
            "item_create",
            {"name": "Hooded lantern"},
            parent=parent,
            temp_id="$item1",
        )
        url = reverse("agent_access:bundle_detail", args=[self.club.slug, parent.pk])
        response = self.client.get(url)
        self.assertContains(response, "Similar item names")

    def test_change_detail_item_update_does_not_flag_self(self):
        """An item_update rename must not warn about the item being renamed."""
        make_item(self.club, "Lantern, Hooded")
        item = make_item(self.club, "Old Lantern")
        change = make_proposed_change(
            self.club,
            self.connection,
            "item_update",
            {"name": "Old Lantern", "new_name": "Hooded lantern"},
            target_id=item.pk,
        )
        url = reverse("agent_access:change_detail", args=[self.club.slug, change.pk])
        response = self.client.get(url)
        self.assertContains(response, "Similar item names")
        # The renamed item itself should not appear as a match
        self.assertNotContains(response, '"Old Lantern" (item #')
        self.assertNotContains(response, '"Old Lantern" (proposal #')

    def test_change_detail_item_create_edited_name_does_not_flag_self(self):
        """An item_create with an admin-edited name must not warn about itself.

        Raw payload name "Hooded lantern" is edited to "Hooded lantern (Large)".
        Without the exclude, the change's own raw name is a subset match of the
        edited name and would flag itself.
        """
        make_item(self.club, "Lantern, Hooded")
        change = make_proposed_change(
            self.club,
            self.connection,
            "item_create",
            {"name": "Hooded lantern"},
        )
        change.edited_payload = {"name": "Hooded lantern (Large)"}
        change.save()
        url = reverse("agent_access:change_detail", args=[self.club.slug, change.pk])
        response = self.client.get(url)
        # Should warn about "Lantern, Hooded" item but not flag the renamed item itself
        self.assertContains(response, "Similar item names")
        self.assertContains(response, "Lantern, Hooded")
        # The renamed item should not appear in the similar-items warning format
        self.assertNotContains(response, '"Old Lantern" (item #')
        self.assertNotContains(response, '"Old Lantern" (proposal #')
