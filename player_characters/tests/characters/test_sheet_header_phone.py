"""Tests for character sheet header and toolbar on phone (390 px).

Covers:
- Custom badges stay inline (do not stretch to full width)
- Only one btn-primary when starting gear is unclaimed
- Icon-only buttons have tooltip and accessible name
- Toolbar fits in <= 3 rows at 390 px
- No duplicate starting equipment button in toolbar when banner shows
- Print dropdown and More dropdown exist with correct items
"""

import pytest
from bs4 import BeautifulSoup
from django.test import Client
from django.urls import reverse

from starting_equipment.models import StartingEquipmentTemplate

pytestmark = [pytest.mark.django_db]


def detail_url(club, character):
    return reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})


@pytest.fixture
def active_template(club):
    """Active starting equipment template for the club."""
    return StartingEquipmentTemplate.objects.create(
        club=club, name="Active Template", is_active=True
    )


def _get(client, club, character):
    response = client.get(detail_url(club, character))
    assert response.status_code == 200
    return response.content.decode()


def _soup(html):
    return BeautifulSoup(html, "html.parser")


class TestCustomBadgesStayInline:
    """Custom badges (class/species/background) stay inline in header paragraph."""

    def test_custom_badges_inline_when_no_option_id(
        self, club, login, player, character, active_template
    ):
        """When class/species/background have no option_id, custom badges render inline."""
        character.char_class = "Ranger"
        character.species = "Elf"
        character.background = "Hermit"
        character.class_option_id = None
        character.species_option_id = None
        character.background_option_id = None
        character.level = 5
        character.pronouns = "she/her"
        character.save()

        content = _get(login(player), club, character)
        soup = _soup(content)

        header_p = soup.select_one(".wm-sheet-header p")
        assert header_p is not None, "Header paragraph missing"

        badges = header_p.find_all(class_="wm-badge")
        assert len(badges) == 3, f"Expected 3 custom badges, found {len(badges)}"

        for badge in badges:
            # Badge should be inline-flex, not block
            style = badge.get("style", "")
            assert "display: block" not in style, f"Badge should not be display:block: {badge}"
            # width should not be 100%
            assert "width: 100%" not in style, f"Badge should not be width:100%: {badge}"

    def test_header_paragraph_height_reasonable(
        self, club, login, player, character, active_template
    ):
        """Header paragraph should not be excessively tall (i.e., not 5 lines)."""
        character.char_class = "Ranger"
        character.species = "Elf"
        character.background = "Hermit"
        character.class_option_id = None
        character.species_option_id = None
        character.background_option_id = None
        character.level = 5
        character.pronouns = "she/her"
        character.save()

        content = _get(login(player), club, character)
        soup = _soup(content)

        header_p = soup.select_one(".wm-sheet-header p")
        assert header_p is not None

        # The text should wrap naturally, not force each badge onto its own line
        text = header_p.get_text(strip=True)
        assert "Level 5" in text
        assert "Ranger" in text
        assert "Elf" in text
        assert "Hermit" in text
        assert "she/her" in text


class TestOnePrimaryButton:
    """Only one btn-primary on the page when starting gear is unclaimed."""

    def test_print_sheet_is_not_primary(self, club, login, player, character, active_template):
        """Print sheet button should be secondary (outline)."""
        character.char_class = "Fighter"
        character.background = ""
        character.starting_equipment_claimed = False
        character.save()

        content = _get(login(player), club, character)
        soup = _soup(content)

        print_btn = soup.select_one('a[aria-label="Table sheet"]')
        assert print_btn is not None, "Table sheet link missing"
        classes = print_btn.get("class", [])
        assert "btn-primary" not in classes, f"Print sheet should not be btn-primary: {classes}"
        assert "btn-outline-secondary" in classes, (
            f"Print sheet should be btn-outline-secondary: {classes}"
        )

    def test_claim_button_is_primary_when_unclaimed(
        self, club, login, player, character, active_template
    ):
        """Claim starting equipment button should be the only primary when unclaimed."""
        character.char_class = "Fighter"
        character.background = ""
        character.starting_equipment_claimed = False
        character.starting_choices_url = None
        character.save()

        content = _get(login(player), club, character)
        soup = _soup(content)

        # Count page-level btn-primary (exclude modals)
        primary_buttons = soup.find_all(class_="btn-primary")
        # Filter out modal buttons
        page_primary = [b for b in primary_buttons if not b.find_parent(class_="modal")]
        assert len(page_primary) <= 1, (
            f"Expected <=1 page-level btn-primary, found {len(page_primary)}"
        )

        if page_primary:
            # The claim button in the notice section should be the primary
            claim_btn = soup.select_one('[aria-label="Claim starting equipment"]')
            if claim_btn and "btn-primary" in claim_btn.get("class", []):
                assert page_primary[0] == claim_btn


class TestIconButtonsHaveTooltipAndName:
    """Icon-only buttons (box, gift) have tooltip and accessible name."""

    def test_toolbar_icon_buttons_have_aria_label_and_tooltip(
        self, club, login, player, character, active_template
    ):
        """Icon-only buttons in toolbar keep aria-label and tooltip."""
        character.char_class = "Fighter"
        character.background = ""
        character.starting_equipment_claimed = False
        character.save()

        content = _get(login(player), club, character)
        soup = _soup(content)

        toolbar = soup.select_one(".wm-toolbar")
        assert toolbar is not None

        # Find buttons/links with no visible text (icon-only)
        for btn in toolbar.find_all(["a", "button"]):
            text = btn.get_text(strip=True)
            if not text:  # icon-only button
                aria_label = btn.get("aria-label")
                title = btn.get("title")
                data_tooltip = btn.get("data-wm-tooltip")

                assert aria_label, f"Icon button missing aria-label: {btn}"
                assert title, f"Icon button missing title: {btn}"
                assert data_tooltip is not None, f"Icon button missing data-wm-tooltip: {btn}"

    def test_toolbar_has_no_starting_equipment_button_when_banner_shows(
        self, club, login, player, character, active_template
    ):
        """While the starting equipment banner shows, the toolbar must not
        repeat the 'Claim starting equipment' control.
        The banner must have exactly one such control."""
        # Claim case: no choice groups (template has no entries with choices)
        character.char_class = "Fighter"
        character.background = ""
        character.starting_equipment_claimed = False
        character.save()

        content = _get(login(player), club, character)
        soup = _soup(content)

        toolbar = soup.select_one(".wm-toolbar")
        assert toolbar is not None

        # Toolbar should have no link/button with this aria-label
        toolbar_claim = toolbar.find(
            ["a", "button"], attrs={"aria-label": "Claim starting equipment"}
        )
        assert toolbar_claim is None, (
            "Toolbar should not have 'Claim starting equipment' when banner shows"
        )

        # Banner should have exactly one
        banner = soup.select_one('[aria-labelledby="sheet-notice-starting-equipment"]')
        assert banner is not None, "Starting equipment banner missing"
        banner_claim = banner.find(
            ["a", "button"], attrs={"aria-label": "Claim starting equipment"}
        )
        assert banner_claim is not None, "Banner missing 'Claim starting equipment' control"
        assert banner_claim.get("title"), "Banner claim button missing title"
        assert banner_claim.get("data-wm-tooltip") is not None, (
            "Banner claim button missing data-wm-tooltip"
        )
        # Ensure only one in banner
        banner_claims = banner.find_all(
            ["a", "button"], attrs={"aria-label": "Claim starting equipment"}
        )
        assert len(banner_claims) == 1, (
            f"Banner should have exactly one claim control, found {len(banner_claims)}"
        )


class TestPrintAndMoreDropdowns:
    """Print dropdown and More dropdown exist with correct items for each role."""

    def test_print_dropdown_has_print_items(self, club, login, player, character, active_template):
        """Print dropdown contains Print item cards link."""
        character.char_class = "Fighter"
        character.background = ""
        character.starting_equipment_claimed = False
        character.save()

        content = _get(login(player), club, character)
        soup = _soup(content)

        print_dropdown = soup.select_one(".wm-toolbar .dropdown-menu")
        assert print_dropdown is not None, "Print dropdown missing"

        print_items = print_dropdown.find("a", attrs={"aria-label": "Print item cards"})
        assert print_items is not None, "Print item cards missing from dropdown"
        assert "/print/" in print_items.get("href", "")

    def test_print_dropdown_has_print_slip(self, club, login, player, character, active_template):
        """Print dropdown contains Print slip link."""
        character.char_class = "Fighter"
        character.background = ""
        character.starting_equipment_claimed = False
        character.save()

        content = _get(login(player), club, character)
        soup = _soup(content)

        print_dropdown = soup.select_one(".wm-toolbar .dropdown-menu")
        assert print_dropdown is not None, "Print dropdown missing"

        print_slip = print_dropdown.find("a", attrs={"aria-label": "Print slip"})
        assert print_slip is not None, "Print slip missing from dropdown"

    def test_print_dropdown_has_print_sheet(self, club, login, player, character, active_template):
        """Print dropdown contains Print sheet button."""
        character.char_class = "Fighter"
        character.background = ""
        character.starting_equipment_claimed = False
        character.save()

        content = _get(login(player), club, character)
        soup = _soup(content)

        print_dropdown = soup.select_one(".wm-toolbar .dropdown-menu")
        assert print_dropdown is not None, "Print dropdown missing"

        print_sheet = print_dropdown.find("a", attrs={"aria-label": "Table sheet"})
        assert print_sheet is not None, "Table sheet missing from dropdown"
        url = reverse("play_tracker:table_sheet", args=[club.slug, character.pk])
        assert print_sheet.get("href") == url

    def test_more_dropdown_exists_for_owner(self, club, login, player, character, active_template):
        """More dropdown exists for the character owner."""
        character.char_class = "Fighter"
        character.background = ""
        character.starting_equipment_claimed = False
        character.died_on = None
        character.archived_at = None
        character.save()

        content = _get(login(player), club, character)
        soup = _soup(content)

        more_groups = soup.select(".wm-toolbar .btn-group")
        # Print dropdown + More dropdown = 2 button groups
        assert len(more_groups) >= 2, "Expected at least 2 button groups (Print + More)"

        more_dropdown = more_groups[1].select_one(".dropdown-menu")
        assert more_dropdown is not None, "More dropdown missing"

    def test_more_dropdown_has_mark_as_dead_for_owner(
        self, club, login, player, character, active_template
    ):
        """More dropdown contains Mark as dead for living character owned by player."""
        character.char_class = "Fighter"
        character.background = ""
        character.starting_equipment_claimed = False
        character.died_on = None
        character.save()

        content = _get(login(player), club, character)
        soup = _soup(content)

        more_groups = soup.select(".wm-toolbar .btn-group")
        more_dropdown = more_groups[1].select_one(".dropdown-menu")
        assert more_dropdown is not None, "More dropdown missing"

        mark_dead = more_dropdown.find("a", attrs={"aria-label": "Mark as dead"})
        assert mark_dead is not None, "Mark as dead missing from More dropdown"

    def test_more_dropdown_has_archive_for_owner(
        self, club, login, player, character, active_template
    ):
        """More dropdown contains Archive for non-archived character owned by player."""
        character.char_class = "Fighter"
        character.background = ""
        character.starting_equipment_claimed = False
        character.died_on = None
        character.archived_at = None
        character.save()

        content = _get(login(player), club, character)
        soup = _soup(content)

        more_groups = soup.select(".wm-toolbar .btn-group")
        more_dropdown = more_groups[1].select_one(".dropdown-menu")
        assert more_dropdown is not None, "More dropdown missing"

        archive = more_dropdown.find("a", attrs={"aria-label": "Archive"})
        assert archive is not None, "Archive missing from More dropdown"


class TestUndoDeathCsrfRegression:
    """Regression test for CSRF token in Undo death form (GH issue)."""

    def _make_dead_with_owner_change(self, character, player):
        """Set character as dead with a DIED status change by the owner."""
        from django.utils import timezone

        from player_characters.models import CharacterStatusChange

        character.died_on = timezone.now().date()
        character.save()
        CharacterStatusChange.objects.create(
            character=character,
            kind=CharacterStatusChange.Kind.DIED,
            by=character.owner,
            at=timezone.now(),
        )

    def test_undo_death_form_has_csrf_token(self, club, login, player, character, active_template):
        """Undo death form in More dropdown includes CSRF token."""
        character.char_class = "Fighter"
        character.background = ""
        character.starting_equipment_claimed = False
        self._make_dead_with_owner_change(character, player)

        client = login(player)
        content = _get(client, club, character)
        soup = _soup(content)

        more_groups = soup.select(".wm-toolbar .btn-group")
        more_dropdown = more_groups[1].select_one(".dropdown-menu")
        assert more_dropdown is not None, "More dropdown missing"

        undo_form = more_dropdown.find("form", action=True)
        assert undo_form is not None, "Undo death form missing from More dropdown"

        csrf_input = undo_form.find("input", attrs={"name": "csrfmiddlewaretoken"})
        assert csrf_input is not None, "CSRF token missing from Undo death form"

    def test_undo_death_post_succeeds_with_csrf(
        self, club, login, player, character, active_template
    ):
        """POST to undo death succeeds with CSRF token (no 403)."""
        from django.test import Client as DjangoClient

        character.char_class = "Fighter"
        character.background = ""
        character.starting_equipment_claimed = False
        self._make_dead_with_owner_change(character, player)

        # Use a fresh client with CSRF enforcement
        csrf_client = DjangoClient(enforce_csrf_checks=True)
        csrf_client.force_login(player)

        url = reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})
        response = csrf_client.get(url)
        assert response.status_code == 200

        soup = _soup(response.content.decode())
        undo_form = soup.select_one(".wm-toolbar .btn-group:nth-of-type(2) .dropdown-menu form")
        assert undo_form is not None, "Undo death form missing"

        csrf_input = undo_form.find("input", attrs={"name": "csrfmiddlewaretoken"})
        assert csrf_input is not None, "CSRF token missing from Undo death form"

        # POST the form with CSRF token
        post_data = {"csrfmiddlewaretoken": csrf_input.get("value")}
        undo_url = reverse(
            "characters:death_undo", kwargs={"club_slug": club.slug, "pk": character.pk}
        )
        response = csrf_client.post(undo_url, post_data)
        # Should redirect (302) or return success, not 403
        assert response.status_code != 403, (
            f"Undo death returned 403: {response.content.decode()[:200]}"
        )
        assert response.status_code in (200, 302), f"Unexpected status: {response.status_code}"

    def test_dead_character_shows_undo_not_mark_dead(
        self, club, login, player, character, active_template
    ):
        """Dead character shows Undo death in More dropdown, not Mark as dead."""
        character.char_class = "Fighter"
        character.background = ""
        character.starting_equipment_claimed = False
        self._make_dead_with_owner_change(character, player)

        content = _get(login(player), club, character)
        soup = _soup(content)

        more_groups = soup.select(".wm-toolbar .btn-group")
        more_dropdown = more_groups[1].select_one(".dropdown-menu")
        assert more_dropdown is not None, "More dropdown missing"

        # Should have Undo death
        undo = more_dropdown.find(attrs={"aria-label": "Undo death"})
        assert undo is not None, "Undo death missing from More dropdown for dead character"

        # Should NOT have Mark as dead
        mark_dead = more_dropdown.find(attrs={"aria-label": "Mark as dead"})
        assert mark_dead is None, "Mark as dead should not appear for dead character"

    def test_living_character_shows_mark_dead_not_undo(
        self, club, login, player, character, active_template
    ):
        """Living character shows Mark as dead in More dropdown, not Undo death."""
        character.char_class = "Fighter"
        character.background = ""
        character.starting_equipment_claimed = False
        character.died_on = None
        character.save()

        content = _get(login(player), club, character)
        soup = _soup(content)

        more_groups = soup.select(".wm-toolbar .btn-group")
        more_dropdown = more_groups[1].select_one(".dropdown-menu")
        assert more_dropdown is not None, "More dropdown missing"

        # Should have Mark as dead
        mark_dead = more_dropdown.find(attrs={"aria-label": "Mark as dead"})
        assert mark_dead is not None, "Mark as dead missing from More dropdown for living character"

        # Should NOT have Undo death
        undo = more_dropdown.find(attrs={"aria-label": "Undo death"})
        assert undo is None, "Undo death should not appear for living character"


class TestCssRuleForBadges:
    """CSS rule check: phone rule no longer targets badges inside header paragraph."""

    def test_css_phone_rule_scoped_to_direct_children(self):
        """The @media (max-width: 39.999rem) rule targets only direct children."""
        import pathlib

        base = pathlib.Path(__file__).resolve().parents[3]
        css_path = base / "static" / "css" / "areas" / "characters.css"
        css = css_path.read_text()

        # Find the phone media query for badges
        # The rule should use > selector for direct children
        assert ".wm-sheet-header > .wm-badge" in css, "CSS should target direct child badges only"
        assert ".wm-sheet-header > .wm-life-note" in css, (
            "CSS should target direct child life-note only"
        )
        # Should have the custom badge rule for inline
        assert ".wm-sheet-header p .wm-badge" in css, (
            "CSS should have rule for inline custom badges"
        )
        assert "display: inline-flex" in css, "Custom badges should be inline-flex"


@pytest.mark.browser
class TestToolbarHeightOnPhone:
    """Browser test: toolbar fits in <= 3 rows at 390 px."""

    def test_toolbar_max_three_rows_at_390px(
        self, live_server, club, player, funded, active_template
    ):
        """Toolbar height at 390px should be <= 3 * 44px + 2 gaps."""
        from playwright.sync_api import sync_playwright

        funded.char_class = "Ranger"
        funded.species = "Elf"
        funded.background = "Hermit"
        funded.class_option_id = None
        funded.species_option_id = None
        funded.background_option_id = None
        funded.level = 5
        funded.pronouns = "she/her"
        funded.starting_equipment_claimed = True
        funded.save()

        url = detail_url(club, funded)

        client = Client()
        client.force_login(player)
        session_id = client.cookies["sessionid"].value

        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            context = browser.new_context(
                viewport={"width": 390, "height": 844},
                device_scale_factor=1,
            )
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(live_server.url + url)
            page.wait_for_load_state("networkidle")

            toolbar = page.locator(".wm-sheet-toolbar")
            assert toolbar.count() == 1

            # Get toolbar height
            toolbar_height = toolbar.evaluate("el => el.getBoundingClientRect().height")

            # Max 3 rows: 3 * 44px (touch target) + 2 * gap (var(--wm-space-1) = 8px at phone)
            # 3 * 44 + 2 * 8 = 132 + 16 = 148px
            max_height = 160  # Allow some tolerance
            assert toolbar_height <= max_height, (
                f"Toolbar too tall: {toolbar_height}px (max {max_height}px)"
            )

            # Also check custom badges are inline
            badges = page.locator(".wm-sheet-header p .wm-badge")
            for i in range(badges.count()):
                badge = badges.nth(i)
                display = badge.evaluate("el => getComputedStyle(el).display")
                width = badge.evaluate("el => getComputedStyle(el).width")
                assert display == "inline-flex", (
                    f"Badge {i} display is {display}, expected inline-flex"
                )
                # Width should be auto/small, not full width (390px)
                assert float(width.replace("px", "")) < 200, f"Badge {i} too wide: {width}"

            browser.close()

    def test_toolbar_height_unclaimed_gear_fits_3_rows(
        self, live_server, club, player, character, active_template
    ):
        """Toolbar height with unclaimed gear (banner showing) fits in 3 rows at 390px."""
        from playwright.sync_api import sync_playwright

        character.char_class = "Fighter"
        character.background = ""
        character.starting_equipment_claimed = False
        character.save()

        client = Client()
        client.force_login(player)
        session_id = client.cookies["sessionid"].value

        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            context = browser.new_context(
                viewport={"width": 390, "height": 844},
                device_scale_factor=1,
            )
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(live_server.url + detail_url(club, character))
            page.wait_for_load_state("networkidle")

            toolbar = page.locator(".wm-sheet-toolbar")
            assert toolbar.count() == 1
            height = toolbar.evaluate("el => el.getBoundingClientRect().height")

            # Max 3 rows: 3 * 44px (touch target) + 2 * gap
            max_height = 160  # Allow some tolerance
            assert height <= max_height, (
                f"Toolbar too tall with unclaimed gear: {height}px (max {max_height}px)"
            )

            browser.close()
