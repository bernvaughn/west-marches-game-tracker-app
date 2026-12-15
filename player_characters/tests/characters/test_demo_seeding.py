"""Tests for demo seeding with starting equipment choice groups."""

import pytest
from django.core.management import call_command
from django.urls import reverse

from character_options.models import Background, CharacterClass
from player_characters.models import Character
from starting_equipment.models import StartingEquipmentTemplate
from starting_equipment.services import get_choice_groups

pytestmark = [pytest.mark.django_db]


def choices_url(club, character):
    return reverse(
        "starting_equipment:choices",
        kwargs={"club_slug": club.slug, "character_pk": character.pk},
    )


def detail_url(club, character):
    return reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})


class TestDemoSeedStartingEquipment:
    """Tests that demo characters get class_option/background_option FKs
    and that the choices page renders with groups."""

    def _run_demo_seed(self):
        call_command("seed_demo", verbosity=0)
        # Returns the demo club
        from accounts.models import Club

        club = Club.objects.get(slug="demo")
        # These tests check the 2014 choice groups, so make that template the active one.
        StartingEquipmentTemplate.objects.filter(club=club).update(is_active=False)
        StartingEquipmentTemplate.objects.filter(club=club, name="2014 D&D Default").update(
            is_active=True
        )
        return club

    def test_demo_characters_have_class_option_fk(self):
        """All 6 demo characters have class_option FK set after seeding."""
        club = self._run_demo_seed()

        for name in [
            "Aria Windrunner",
            "Wren Thistledown",
            "Pip Quickfoot",
            "Borin Stonefist",
            "Garrick Ashdown",
            "Tilda Brightwater",
        ]:
            character = Character.objects.get(club=club, name=name)
            assert character.class_option is not None, f"{name} missing class_option"
            assert character.class_option.name == character.char_class, (
                f"{name} class_option mismatch: "
                f"FK={character.class_option.name}, text={character.char_class}"
            )

    def test_demo_characters_have_background_option_fk(self):
        """All 6 demo characters have background_option FK set after seeding."""
        club = self._run_demo_seed()

        expected_backgrounds = {
            "Aria Windrunner": "Guide",
            "Wren Thistledown": "Criminal",
            "Pip Quickfoot": "Wayfarer",
            "Borin Stonefist": "Soldier",
            "Garrick Ashdown": "Soldier",
            "Tilda Brightwater": "Acolyte",
        }

        for name, expected_bg in expected_backgrounds.items():
            character = Character.objects.get(club=club, name=name)
            assert character.background_option is not None, f"{name} missing background_option"
            assert character.background_option.name == expected_bg, (
                f"{name} background_option mismatch: "
                f"FK={character.background_option.name}, expected={expected_bg}"
            )

    def test_demo_characters_have_choice_groups_via_service(self):
        """get_choice_groups() returns groups for all demo characters."""
        club = self._run_demo_seed()
        template = StartingEquipmentTemplate.objects.filter(club=club, is_active=True).first()
        assert template is not None

        # Aria Windrunner (Ranger/Guide): 3 class groups
        aria = Character.objects.get(club=club, name="Aria Windrunner")
        groups = get_choice_groups(aria, template)
        assert len(groups) == 3
        assert all(g.source == "class" for g in groups)

        # Wren Thistledown (Rogue/Criminal): 3 class groups
        wren = Character.objects.get(club=club, name="Wren Thistledown")
        groups = get_choice_groups(wren, template)
        assert len(groups) == 3
        assert all(g.source == "class" for g in groups)

        # Pip Quickfoot (Rogue/Wayfarer): 3 class groups
        pip = Character.objects.get(club=club, name="Pip Quickfoot")
        groups = get_choice_groups(pip, template)
        assert len(groups) == 3
        assert all(g.source == "class" for g in groups)

        # Borin Stonefist (Fighter/Soldier): 4 class + 1 background group
        borin = Character.objects.get(club=club, name="Borin Stonefist")
        groups = get_choice_groups(borin, template)
        assert len(groups) == 5
        class_groups = [g for g in groups if g.source == "class"]
        bg_groups = [g for g in groups if g.source == "background"]
        assert len(class_groups) == 4
        assert len(bg_groups) == 1
        assert bg_groups[0].slug == "gaming_set"

        # Garrick Ashdown (Fighter/Soldier): 4 class + 1 background group
        garrick = Character.objects.get(club=club, name="Garrick Ashdown")
        groups = get_choice_groups(garrick, template)
        assert len(groups) == 5
        class_groups = [g for g in groups if g.source == "class"]
        bg_groups = [g for g in groups if g.source == "background"]
        assert len(class_groups) == 4
        assert len(bg_groups) == 1
        assert bg_groups[0].slug == "gaming_set"

        # Tilda Brightwater (Cleric/Acolyte): 4 class groups
        tilda = Character.objects.get(club=club, name="Tilda Brightwater")
        groups = get_choice_groups(tilda, template)
        assert len(groups) == 4
        assert all(g.source == "class" for g in groups)

    def test_choices_page_renders_200_for_demo_characters(self, login):
        """GET choices page returns 200 and renders choice groups for demo characters.
        Archived/dead characters redirect to detail page."""
        club = self._run_demo_seed()

        # Use gm user who can access all characters in the demo club
        from accounts.models import Membership

        gm = Membership.objects.get(club=club, user__email="gm@example.com")
        client = login(gm.user)

        # Non-archived, living characters should render 200
        for name in [
            "Aria Windrunner",
            "Wren Thistledown",
            "Borin Stonefist",
            "Tilda Brightwater",
        ]:
            character = Character.objects.get(club=club, name=name)
            response = client.get(choices_url(club, character))
            assert response.status_code == 200, (
                f"{name}: choices page returned {response.status_code}"
            )
            content = response.content.decode()
            assert "Choose starting equipment" in content
            # Each character should have at least one choice group rendered
            assert "Choose one option per group" in content, f"{name}: no choice groups rendered"

        # Archived character (Pip Quickfoot) should redirect to detail
        pip = Character.objects.get(club=club, name="Pip Quickfoot")
        assert pip.is_archived
        response = client.get(choices_url(club, pip))
        assert response.status_code == 302
        assert response.url == detail_url(club, pip)

        # Dead character (Garrick Ashdown) should redirect to detail
        garrick = Character.objects.get(club=club, name="Garrick Ashdown")
        assert garrick.is_dead
        response = client.get(choices_url(club, garrick))
        assert response.status_code == 302
        assert response.url == detail_url(club, garrick)

    def test_second_seed_is_idempotent_keeps_fks(self):
        """Second seed run keeps the FKs (idempotent)."""
        club = self._run_demo_seed()

        # Capture FKs after first seed
        aria = Character.objects.get(club=club, name="Aria Windrunner")
        first_class_fk = aria.class_option_id
        first_bg_fk = aria.background_option_id

        borin = Character.objects.get(club=club, name="Borin Stonefist")
        first_borin_class_fk = borin.class_option_id
        first_borin_bg_fk = borin.background_option_id

        # Run seed again
        club = self._run_demo_seed()

        # FKs should be unchanged
        aria.refresh_from_db()
        assert aria.class_option_id == first_class_fk
        assert aria.background_option_id == first_bg_fk

        borin.refresh_from_db()
        assert borin.class_option_id == first_borin_class_fk
        assert borin.background_option_id == first_borin_bg_fk

    def test_user_edited_fk_not_overwritten(self):
        """A user-edited FK is not overwritten by a re-run of seed."""
        club = self._run_demo_seed()

        # Simulate user editing Aria's class_option to a different class
        aria = Character.objects.get(club=club, name="Aria Windrunner")
        fighter = CharacterClass.objects.for_club(club).get(name="Fighter")
        aria.class_option = fighter
        aria.save(update_fields=["class_option"])
        edited_class_fk = aria.class_option_id

        borin = Character.objects.get(club=club, name="Borin Stonefist")
        acolyte = Background.objects.for_club(club).get(name="Acolyte")
        borin.background_option = acolyte
        borin.save(update_fields=["background_option"])
        edited_bg_fk = borin.background_option_id

        # Run seed again
        club = self._run_demo_seed()

        # User edits should survive
        aria.refresh_from_db()
        assert aria.class_option_id == edited_class_fk, "User-edited class_option was overwritten"
        assert aria.class_option.name == "Fighter"

        borin.refresh_from_db()
        assert borin.background_option_id == edited_bg_fk, (
            "User-edited background_option was overwritten"
        )
        assert borin.background_option.name == "Acolyte"

    def test_create_character_with_dropdown_choices_redirects_to_choices_page(self, login):
        """User-created character with valid dropdown selections reaches choices page."""
        club = self._run_demo_seed()

        # Create a player membership in the demo club
        from accounts.models import Membership, User

        user = User.objects.create_user(
            "testplayer@example.com", password="pw", display_name="Test Player"
        )
        Membership.objects.create(user=user, club=club)
        client = login(user)

        # Create a character with Fighter class and Acolyte background (valid dropdown options)
        response = client.post(
            reverse("characters:create", kwargs={"club_slug": club.slug}),
            {"name": "Test Fighter", "char_class": "Fighter", "background": "Acolyte"},
        )
        assert response.status_code == 302

        character = Character.objects.get(name="Test Fighter")
        character.refresh_from_db()

        # FKs should be set
        assert character.class_option is not None
        assert character.class_option.name == "Fighter"
        assert character.background_option is not None
        assert character.background_option.name == "Acolyte"

        # Should redirect to choices page because there are choice groups
        assert response.url == choices_url(club, character)

        # Verify choices page renders
        response = client.get(choices_url(club, character))
        assert response.status_code == 200
        content = response.content.decode()
        assert "Choose starting equipment" in content
        assert "Choose one option per group" in content

    def test_create_character_with_custom_class_shows_warning(self, login):
        """User-created character with custom class but valid background
        reaches choices page (background groups exist) and shows warning."""
        club = self._run_demo_seed()

        # Create a player membership in the demo club
        from accounts.models import Membership, User

        user = User.objects.create_user(
            "testplayer2@example.com", password="pw", display_name="Test Player 2"
        )
        Membership.objects.create(user=user, club=club)
        client = login(user)

        # Create a character with custom class (Other + freetext) but valid background
        # Soldier has a gaming_set choice group
        response = client.post(
            reverse("characters:create", kwargs={"club_slug": club.slug}),
            {"name": "Custom Fighter", "char_class": "Custom Fighter", "background": "Soldier"},
        )
        assert response.status_code == 302

        character = Character.objects.get(name="Custom Fighter")
        character.refresh_from_db()

        # FK should NOT be set for custom class
        assert character.class_option is None
        assert character.char_class == "Custom Fighter"
        # But background FK should be set
        assert character.background_option is not None
        assert character.background_option.name == "Soldier"

        # Should redirect to choices page because background has choice groups
        assert response.url == choices_url(club, character)

        # Verify choices page renders and shows warning in reasons section
        response = client.get(choices_url(club, character))
        assert response.status_code == 200
        content = response.content.decode()
        assert "Choose starting equipment" in content
        assert "Choose one option per group" in content
        # Warning about custom class should be in reasons section
        assert "Custom Fighter" in content
        assert "custom value" in content

    def test_create_character_with_no_class_shows_warning(self, login):
        """User-created character with no class but valid background
        reaches choices page (background groups exist) and shows warning."""
        club = self._run_demo_seed()

        # Create a player membership in the demo club
        from accounts.models import Membership, User

        user = User.objects.create_user(
            "testplayer3@example.com", password="pw", display_name="Test Player 3"
        )
        Membership.objects.create(user=user, club=club)
        client = login(user)

        # Create a character with no class selected but valid background
        # Soldier has a gaming_set choice group
        response = client.post(
            reverse("characters:create", kwargs={"club_slug": club.slug}),
            {"name": "No Class", "background": "Soldier"},
        )
        assert response.status_code == 302

        character = Character.objects.get(name="No Class")
        character.refresh_from_db()

        assert character.class_option is None
        assert character.char_class == ""

        # Should redirect to choices page because background has choice groups
        assert response.url == choices_url(club, character)

        # Verify choices page renders and shows warning in reasons section
        response = client.get(choices_url(club, character))
        assert response.status_code == 200
        content = response.content.decode()
        assert "Choose starting equipment" in content
        assert "Choose one option per group" in content
        # Warning about missing class should be in reasons section
        assert "No class is set" in content


class TestDemoSeedIdempotency:
    """Tests that demo seed is fully idempotent."""

    def test_seed_twice_creates_same_characters(self):
        """Running seed twice creates the same characters with same data."""
        call_command("seed_demo", verbosity=0)
        from accounts.models import Club

        club = Club.objects.get(slug="demo")

        first_characters = list(
            Character.objects.filter(club=club)
            .order_by("name")
            .values(
                "name",
                "char_class",
                "background",
                "level",
                "class_option_id",
                "background_option_id",
            )
        )

        call_command("seed_demo", verbosity=0)

        second_characters = list(
            Character.objects.filter(club=club)
            .order_by("name")
            .values(
                "name",
                "char_class",
                "background",
                "level",
                "class_option_id",
                "background_option_id",
            )
        )

        assert first_characters == second_characters

    def test_seed_twice_does_not_duplicate_gear(self):
        """Running seed twice does not duplicate starting gear ledger entries."""
        call_command("seed_demo", verbosity=0)
        from accounts.models import Club
        from ledger.models import LedgerEntry

        club = Club.objects.get(slug="demo")

        # Count gear entries for each demo character
        aria = Character.objects.get(club=club, name="Aria Windrunner")
        first_count = LedgerEntry.objects.filter(character=aria, note="Demo: starting gear").count()

        call_command("seed_demo", verbosity=0)

        aria.refresh_from_db()
        second_count = LedgerEntry.objects.filter(
            character=aria, note="Demo: starting gear"
        ).count()

        assert first_count == second_count
        assert first_count == 1  # Should be exactly 1
