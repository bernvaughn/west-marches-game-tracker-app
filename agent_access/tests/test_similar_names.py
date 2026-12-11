"""Unit tests for agent_access/similar_names.py and integration with validate,
propose tools, and admin pages."""

from decimal import Decimal

from django.test import TestCase
from django.test.client import Client

from accounts.tests.test_base import BaseClubTestCase
from agent_access.mcp.tools_bundles import propose_bundle
from agent_access.mcp.tools_items import propose_item, propose_item_update
from agent_access.models import ProposedChange
from agent_access.services.validate import validate_proposal
from agent_access.similar_names import find_similar_item_names, format_similar_warning, normalize_words
from agent_access.tests.conftest import make_connection
from items.models import Item


def make_item(club, name="Test Item", retired=False):
    """Helper to create an item in a club."""
    return Item.objects.create(
        club=club,
        name=name,
        weight_hundredth_lb=int(Decimal("1.00") * 100),
        retired=retired,
    )


def make_proposed_change(club, connection, kind, payload, status=ProposedChange.Status.PENDING):
    """Helper to create a ProposedChange in a club."""
    return ProposedChange.objects.create(
        club=club,
        connection=connection,
        kind=kind,
        payload=payload,
        status=status,
    )


class NormalizeWordsTests(TestCase):
    """Tests for normalize_words()."""

    def test_casefold(self):
        self.assertEqual(normalize_words("Hooded Lantern"), frozenset({"hooded", "lantern"}))

    def test_brackets_dropped(self):
        self.assertEqual(
            normalize_words("Hempen rope (50 ft)"),
            frozenset({"hempen", "rope", "ft"}),
        )

    def test_punctuation_split(self):
        self.assertEqual(
            normalize_words("Lantern, Hooded"),
            frozenset({"lantern", "hooded"}),
        )

    def test_plural_singular(self):
        self.assertEqual(
            normalize_words("Torches"),
            frozenset({"torch"}),
        )
        self.assertEqual(
            normalize_words("Cities"),
            frozenset({"city"}),
        )
        self.assertEqual(
            normalize_words("Boxes"),
            frozenset({"box"}),
        )
        self.assertEqual(
            normalize_words("Watches"),
            frozenset({"watch"}),
        )

    def test_trailing_s_not_ss(self):
        self.assertEqual(
            normalize_words("glass"),
            frozenset({"glass"}),  # ends with ss, not stripped
        )

    def test_short_words_kept(self):
        self.assertEqual(
            normalize_words("us oil"),
            frozenset({"us", "oil"}),  # us is 3 letters, kept
        )

    def test_word_order_lost(self):
        self.assertEqual(
            normalize_words("A B C"),
            frozenset({"c", "b", "a"}),
        )


class FindSimilarTests(BaseClubTestCase):
    """Tests for find_similar_item_names()."""

    def setUp(self):
        super().setUp()
        self.connection = make_connection(self.club, self.user)

    def test_equal_sets_match(self):
        # Hooded lantern vs Lantern, Hooded
        make_item(self.club, "Lantern, Hooded")
        matches = find_similar_item_names(self.club, "Hooded lantern")
        names = [m["name"] for m in matches]
        self.assertIn("Lantern, Hooded", names)
        self.assertEqual(matches[0]["item_id"], Item.objects.get(name="Lantern, Hooded").pk)

    def test_subset_match(self):
        # Rope vs Hempen rope (50 ft) -> bracket dropped
        make_item(self.club, "Hempen rope (50 ft)")
        matches = find_similar_item_names(self.club, "Rope")
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["name"], "Hempen rope (50 ft)")

    def test_no_match_for_different_words(self):
        # Rope vs Ropewalk Token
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
        matches = find_similar_item_names(self.club, "LANTERN")
        self.assertEqual(len(matches), 1)

    def test_punctuation_ignored(self):
        make_item(self.club, "Magic Sword")
        matches = find_similar_item_names(self.club, "Magic, Sword!")
        self.assertEqual(len(matches), 1)

    def test_cap_at_5_closest_first(self):
        # Add 7 items, all contain "thing", score varies
        for i in range(7):
            make_item(self.club, f"thing {i}")
        matches = find_similar_item_names(self.club, "thing")
        self.assertEqual(len(matches), 5)
        # All have score 1.0 (thing ⊂ thing {i}), sorted by name casefold
        self.assertEqual(matches[0]["name"], "thing 0")
        self.assertEqual(matches[4]["name"], "thing 4")

    def test_retired_item_ignored(self):
        make_item(self.club, "Retired Thing", retired=True)
        matches = find_similar_item_names(self.club, "Retired Thing")
        self.assertEqual(matches, [])

    def test_other_club_ignored(self):
        # Create another club
        from accounts.models import Club
        other_club = Club.objects.create(name="Other Club", slug="other-club")
        make_item(other_club, "Other Thing")
        make_item(self.club, "This Thing")
        matches = find_similar_item_names(self.club, "This Thing")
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


class ValidateSimilarTests(BaseClubTestCase):
    """Tests for similar items warning in validate()."""

    def setUp(self):
        super().setUp()
        self.connection = make_connection(self.club, self.user)
        make_item(self.club, "Lantern, Hooded")

    def test_item_create_warning(self):
        result = validate_proposal(
            self.connection, "item_create", {"name": "Hooded lantern"}
        )
        self.assertTrue(result["valid"])
        self.assertIn("Similar item names", " ".join(result["warnings"]))
        self.assertIn("similar_items", result)
        self.assertEqual(len(result["similar_items"]), 1)
        self.assertEqual(result["similar_items"][0]["name"], "Lantern, Hooded")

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
        # No new_name, no similar items warning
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

    def test_exact_name_still_errors(self):
        make_item(self.club, "Exact Name")
        result = validate_proposal(self.connection, "item_create", {"name": "Exact Name"})
        self.assertFalse(result["valid"])
        self.assertTrue(any("already exists" in e.lower() or "name" in e.lower() for e in result["errors"]))

    def test_similar_never_blocks(self):
        make_item(self.club, "Blocked Name")
        result = validate_proposal(self.connection, "item_create", {"name": "Blocked"})
        self.assertTrue(result["valid"])
        self.assertIn("Similar item names", " ".join(result["warnings"]))


class ProposeItemSimilarTests(BaseClubTestCase):
    """Tests for similar items in propose_item and propose_item_update."""

    def setUp(self):
        super().setUp()
        self.connection = make_connection(self.club, self.user)

    def test_propose_item_has_warnings(self):
        make_item(self.club, "Lantern, Hooded")
        result = propose_item(self.connection.club_agent_connection(), "Hooded lantern", "desc")
        self.assertIn("warnings", result)
        self.assertIn("similar_items", result)
        self.assertIn("Similar item names", " ".join(result["warnings"]))

    def test_propose_item_no_match(self):
        make_item(self.club, "Completely Different Thing")
        result = propose_item(self.connection.club_agent_connection(), "Something Else", "desc")
        self.assertEqual(result["warnings"], [])
        self.assertEqual(result["similar_items"], [])

    def test_propose_item_update_with_new_name(self):
        make_item(self.club, "Old Item")
        make_item(self.club, "Lantern, Hooded")
        result = propose_item_update(
            self.connection.club_agent_connection(),
            name="Old Item",
            new_name="Hooded lantern",
        )
        self.assertIn("warnings", result)
        self.assertIn("similar_items", result)


class ProposeBundleSimilarTests(BaseClubTestCase):
    """Tests for similar items in propose_bundle."""

    def setUp(self):
        super().setUp()
        self.connection = make_connection(self.club, self.user)

    def test_propose_bundle_child_warning(self):
        make_item(self.club, "Lantern, Hooded")
        result = propose_bundle(
            self.connection.club_agent_connection(),
            items=[
                {
                    "temp_id": "$item1",
                    "name": "Hooded lantern",
                }
            ],
        )
        self.assertIn("warnings", result)
        self.assertIn("similar_items", result)
        self.assertTrue(any("Hooded lantern" in w for w in result["warnings"]))


class AdminPageSimilarTests(BaseClubTestCase):
    """Tests for similar items on admin review pages."""

    def setUp(self):
        super().setUp()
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
        url = f"/agent_access/{self.club.slug}/changes/{change.pk}/"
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
        url = f"/agent_access/{self.club.slug}/bundles/{parent.pk}/"
        response = self.client.get(url)
        self.assertContains(response, "Similar item names")
