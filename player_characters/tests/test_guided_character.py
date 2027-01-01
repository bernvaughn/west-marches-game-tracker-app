"""Guided first character: two short steps that end on the starting gear."""

import re

import pytest
from django.test import override_settings
from django.urls import reverse

from accounts.models import Membership, User
from character_options.models import CharacterClass
from downtime.services import balance
from items.models import Item
from player_characters import setup
from player_characters.models import Character
from sandbox.models import DemoSandbox
from starting_equipment.models import (
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentTemplate,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U549")]

OTHER = "Other"


def guided_url(club):
    return reverse("characters:guided", kwargs={"club_slug": club.slug})


def guided_details_url(club):
    return reverse("characters:guided_details", kwargs={"club_slug": club.slug})


def create_url(club):
    return reverse("characters:create", kwargs={"club_slug": club.slug})


def mine_url(club):
    return reverse("characters:mine", kwargs={"club_slug": club.slug})


def dashboard_url(club):
    return reverse("accounts:player_dashboard", kwargs={"club_slug": club.slug})


def choices_url(club, character):
    return reverse(
        "starting_equipment:choices",
        kwargs={"club_slug": club.slug, "character_pk": character.pk},
    )


def reveal_url(club, character):
    return reverse(
        "characters:starting_reveal",
        kwargs={"club_slug": club.slug, "pk": character.pk},
    )


def setup_next_url(club, character):
    return reverse("characters:setup_next", kwargs={"club_slug": club.slug, "pk": character.pk})


def hub_url(club, character):
    return reverse("characters:setup", kwargs={"club_slug": club.slug, "pk": character.pk})


def detail_url(club, character):
    return reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})


@pytest.fixture
def active_template(club):
    return StartingEquipmentTemplate.objects.create(club=club, name="Test Template", is_active=True)


@pytest.fixture
def fighter_class(club):
    return CharacterClass.objects.create(club=club, name="Fighter", is_active=True, sort_order=10)


@pytest.fixture
def foreign_member(other_club):
    user = User.objects.create_user("foreign@example.com", password="pw", display_name="Foreign")
    Membership.objects.create(user=user, club=other_club)
    return user


def post_step2(client, club, **data):
    base = {
        "name": "Aria",
        "pronouns": "",
        "char_class": "",
        "species": "",
        "background": "",
    }
    base.update(data)
    return client.post(guided_details_url(club), base)


class TestStep1:
    @pytest.mark.story("U804")
    def test_get_shows_step1_and_links_to_full_form(self, club, login, player):
        client = login(player)
        response = client.get(guided_url(club))
        assert response.status_code == 200
        content = response.content.decode()
        assert "Step 1: Name" in content
        assert "Use the full form" in content
        assert create_url(club) in content

    @pytest.mark.story("U804")
    def test_get_progress_bar(self, club, login, player):
        client = login(player)
        response = client.get(guided_url(club))
        assert response.status_code == 200
        content = response.content.decode()
        assert 'aria-label="Setup progress"' in content
        assert "More steps follow, based on your class." in content
        assert "<progress" not in content
        assert "wm-desk-meter" not in content


class TestStep2:
    @pytest.mark.story("U804")
    def test_get_with_name_shows_step2_with_hidden_values(self, club, login, player):
        client = login(player)
        response = client.get(guided_details_url(club), {"name": "Aria", "pronouns": "they/them"})
        assert response.status_code == 200
        content = response.content.decode()
        assert "Step 2: Class and origin" in content
        assert 'name="name" value="Aria"' in content
        assert 'name="pronouns" value="they/them"' in content
        assert "Creating" in content and "Aria" in content
        assert "Use the full form" in content
        assert create_url(club) in content

    @pytest.mark.story("U804")
    def test_get_with_blank_name_rerenders_step1_with_error(self, club, login, player):
        client = login(player)
        response = client.get(guided_details_url(club), {"name": "", "pronouns": "they/them"})
        assert response.status_code == 200
        content = response.content.decode()
        assert "Step 1: Name" in content
        assert "This field is required" in content

    @pytest.mark.story("U549")
    def test_post_creates_level_one_character_owned_by_player(self, club, login, player):
        client = login(player)
        owner = Membership.objects.get(user=player, club=club)
        response = post_step2(client, club, name="Aria", pronouns="she/her", char_class="Fighter")
        assert response.status_code == 302
        character = Character.objects.get(name="Aria")
        assert character.level == 1
        assert character.owner == owner
        assert character.club == club
        assert character.pronouns == "she/her"

    @pytest.mark.story("U549")
    def test_post_other_free_text_keeps_the_free_text(self, club, login, player):
        client = login(player)
        response = post_step2(
            client,
            club,
            name="Borin",
            pronouns=OTHER,
            pronouns_freetext="he/him",
            char_class=OTHER,
            char_class_freetext="Homebrew Class",
        )
        assert response.status_code == 302
        character = Character.objects.get(name="Borin")
        assert character.pronouns == "he/him"
        assert character.char_class == "Homebrew Class"

    @pytest.mark.story("U804")
    def test_post_bad_name_rerenders_step1_with_error(self, club, login, player):
        client = login(player)
        response = post_step2(client, club, name="")
        assert response.status_code == 200
        content = response.content.decode()
        assert "Step 1: Name" in content
        assert "This field is required" in content

    @pytest.mark.story("U549")
    def test_routing_class_with_choices_goes_to_choices_page(
        self, club, login, player, active_template, fighter_class
    ):
        longsword = Item.objects.create(club=club, name="Longsword", value_cp=1500)
        entry = StartingEquipmentClassEntry.objects.create(
            template=active_template,
            class_option=fighter_class,
            min_level=1,
            max_level=20,
            coins_cp=0,
        )
        StartingEquipmentClassLine.objects.create(
            class_entry=entry, item=longsword, quantity=1, is_choice=True, choice_group="weapon"
        )
        client = login(player)
        response = post_step2(client, club, name="Aria", char_class="Fighter")
        assert response.status_code == 302
        character = Character.objects.get(name="Aria")
        assert response.url == choices_url(club, character)

    @pytest.mark.story("U549")
    def test_routing_fixed_gear_goes_to_reveal(
        self, club, login, player, active_template, fighter_class
    ):
        longsword = Item.objects.create(club=club, name="Longsword", value_cp=1500)
        entry = StartingEquipmentClassEntry.objects.create(
            template=active_template,
            class_option=fighter_class,
            min_level=1,
            max_level=20,
            coins_cp=100,
        )
        StartingEquipmentClassLine.objects.create(
            class_entry=entry, item=longsword, quantity=1, is_choice=False
        )
        client = login(player)
        response = post_step2(client, club, name="Aria", char_class="Fighter")
        assert response.status_code == 302
        character = Character.objects.get(name="Aria")
        assert response.url == reveal_url(club, character)

    @pytest.mark.story("U804")
    def test_routing_no_template_goes_to_setup_next(self, club, login, player):
        client = login(player)
        response = post_step2(client, club, name="Aria", char_class="Fighter")
        assert response.status_code == 302
        character = Character.objects.get(name="Aria")
        assert response.url == setup_next_url(club, character)


class TestLimits:
    @pytest.mark.story("U549")
    def test_plan_limit_blocks_creation(self, club, login, player):
        owner_user = User.objects.create_user("owner@example.com", password="pw", plan="free")
        club.owner = owner_user
        club.save()
        owner_m = Membership.objects.get(user=player, club=club)
        for i in range(15):
            Character.objects.create(club=club, owner=owner_m, name=f"f{i}")
        client = login(player)
        response = post_step2(client, club, name="Too Many")
        assert response.status_code == 200
        assert b"See the plans" in response.content
        assert Character.objects.filter(club=club).count() == 15


class TestDemo:
    @pytest.mark.story("U549")
    @override_settings(DEMO_MODE=True)
    def test_demo_second_try_redirects_to_first_character(self, club, login, player):
        from django.utils import timezone

        DemoSandbox.objects.create(
            club=club,
            visitor=player,
            slot=1,
            claimed_at=timezone.now(),
            last_seen_at=timezone.now(),
        )
        client = login(player)
        response = post_step2(client, club, name="Pip")
        assert response.status_code == 302
        character = Character.objects.get(name="Pip")
        assert balance(character) == 3
        for response in (
            client.get(guided_url(club)),
            client.post(guided_details_url(club), {"name": "Second"}),
        ):
            assert response.status_code == 302
            assert response["Location"] == detail_url(club, character)
        assert Character.objects.filter(club=club).count() == 1


class TestScope:
    @pytest.mark.story("U549")
    def test_foreign_member_gets_403_or_404(self, club, login, foreign_member):
        client = login(foreign_member)
        assert client.get(guided_url(club)).status_code in (403, 404)
        assert client.post(guided_details_url(club), {"name": "Aria"}).status_code in (403, 404)

    @pytest.mark.story("U549")
    def test_anonymous_is_sent_to_login(self, club, client):
        assert client.get(guided_url(club)).status_code == 302
        assert client.post(guided_details_url(club), {"name": "Aria"}).status_code == 302


class TestLinks:
    @pytest.mark.story("U549")
    def test_mine_empty_links_to_guided(self, club, login, player):
        client = login(player)
        response = client.get(mine_url(club))
        assert response.status_code == 200
        content = response.content.decode()
        assert f'class="btn btn-primary" href="{guided_url(club)}"' in content

    @pytest.mark.story("U549")
    def test_dashboard_links_to_guided_not_index(self, club, login, player):
        client = login(player)
        response = client.get(dashboard_url(club))
        assert response.status_code == 200
        content = response.content.decode()
        assert f'href="{guided_url(club)}"' in content
        assert (
            f'href="{reverse("characters:index", kwargs={"club_slug": club.slug})}"' not in content
        )


class TestTruthfulSteps:
    @pytest.mark.story("U804")
    def test_step_texts_and_progress_values(self, club, login, player):
        client = login(player)
        one = client.get(guided_url(club)).content.decode()
        two = client.get(guided_details_url(club), {"name": "Aria"}).content.decode()
        assert "Step 1: Name" in one
        assert "Step 2: Class and origin" in two
        assert "More steps follow" in one and "More steps follow" in two
        assert " of 2" not in one + two
        assert "<progress" not in one + two

    @pytest.mark.story("U722")
    def test_guided_placeholders_and_full_form_dash(self, club, login, player):
        client = login(player)
        two = client.get(guided_details_url(club), {"name": "Aria"}).content.decode()
        for label in ("Choose a class", "Choose a species", "Choose a background"):
            assert label in two
        assert "You can pick this later." in two
        full = client.get(create_url(club)).content.decode()
        assert ">—</option>" in full
        assert "Choose a class" not in full

    @pytest.mark.story("U722")
    def test_card_and_full_form_link_outside_button_row(self, club, login, player):
        client = login(player)
        for response in (
            client.get(guided_url(club)),
            client.get(guided_details_url(club), {"name": "Aria"}),
        ):
            content = response.content.decode()
            assert 'class="wm-card"' in content
            assert "wm-sheet-box" not in content
            assert content.index("</form>") < content.index("Use the full form")

    @pytest.mark.story("U722")
    def test_gear_line_follows_active_template(self, club, login, player):
        client = login(player)
        url = guided_details_url(club)
        line = "Next you see your starting gear."
        assert line not in client.get(url, {"name": "Aria"}).content.decode()
        template = StartingEquipmentTemplate.objects.create(club=club, name="Off", is_active=False)
        assert line not in client.get(url, {"name": "Aria"}).content.decode()
        template.is_active = True
        template.save()
        assert line in client.get(url, {"name": "Aria"}).content.decode()

    @pytest.mark.story("U722")
    def test_markup_has_balanced_divs(self, club, login, player):
        client = login(player)
        for response in (
            client.get(guided_url(club)),
            client.get(guided_details_url(club), {"name": "Aria"}),
        ):
            content = response.content.decode()
            main = content[content.index("<main") : content.index("</main>")]
            assert main.count("<div") == main.count("</div>")

    @pytest.mark.story("U722")
    def test_step2_fields_are_not_in_the_narrow_grid(self, club, login, player):
        client = login(player)
        content = client.get(guided_details_url(club), {"name": "Aria"}).content.decode()
        assert "wm-sheet-header-fields" not in content


@pytest.mark.story("U804")
class TestSetupStart:
    def test_guided_post_opens_setup(self, club, login, player):
        post_step2(login(player), club, name="Aria", char_class="Fighter")
        assert Character.objects.get(name="Aria").setup_open is True

    def test_full_form_opens_setup(self, club, login, player):
        response = login(player).post(create_url(club), {"name": "Full"})
        character = Character.objects.get(name="Full")
        assert character.setup_open is True
        assert response.url == hub_url(club, character)

    def test_full_form_by_gm_for_member_opens_setup(self, club, login, game_master, other_player):
        owner = Membership.objects.get(user=other_player, club=club)
        response = login(game_master).post(create_url(club), {"name": "Gift", "owner": owner.pk})
        character = Character.objects.get(name="Gift")
        assert character.setup_open is True
        assert character.owner == owner
        assert response.url == hub_url(club, character)

    def test_edit_completing_origin_continues_setup(self, club, login, player, character):
        character.setup_open = True
        character.char_class = character.species = character.background = ""
        character.save()
        response = login(player).post(
            reverse("characters:edit", kwargs={"club_slug": club.slug, "pk": character.pk}),
            {
                "name": character.name,
                "char_class": "Fighter",
                "species": "Elf",
                "background": "Sage",
            },
        )
        character.refresh_from_db()
        assert response.status_code == 302
        assert response.url == setup.step_after(character, "origin").url

    def test_edit_description_after_origin_goes_to_hub(self, club, login, player, character):
        character.setup_open = True
        character.char_class, character.species, character.background = "Fighter", "Elf", "Sage"
        character.save()
        response = login(player).post(
            reverse("characters:edit", kwargs={"club_slug": club.slug, "pk": character.pk}),
            {
                "name": character.name,
                "char_class": "Fighter",
                "species": "Elf",
                "background": "Sage",
                "description": "Tall",
            },
        )
        character.refresh_from_db()
        assert response.status_code == 302
        assert response.url == setup.hub_url(character)

    def test_edit_with_setup_closed_opens_sheet(self, club, login, player, character):
        assert character.setup_open is False
        response = login(player).post(
            reverse("characters:edit", kwargs={"club_slug": club.slug, "pk": character.pk}),
            {"name": character.name, "description": "n"},
        )
        assert response.url == detail_url(club, character)

    def test_guided_pages_have_no_unstyled_classes(self, club, login, player):
        client = login(player)
        for page in (
            client.get(guided_url(club)).content.decode(),
            client.get(guided_details_url(club), {"name": "Aria"}).content.decode(),
        ):
            assert "wm-guided-" not in page
            assert "wm-desk-meter" not in page
            assert page.count("character_form.js") == 1


HINT = "Pick a class to get starting gear."


@pytest.mark.story("U922")
class TestSkippedClass:
    def test_guided_step2_without_class_lands_on_hub(self, club, login, player, active_template):
        client = login(player)
        response = post_step2(client, club)
        character = Character.objects.get(name="Aria")
        assert response.url == hub_url(club, character)
        content = client.get(response.url).content.decode()
        assert content.count(HINT) == 1
        assert "Created Aria." in content
        assert "No class is set" not in content
        assert "No background is set" not in content

    def test_full_form_without_class_lands_on_hub(self, club, login, player, active_template):
        client = login(player)
        response = client.post(create_url(club), {"name": "Aria"})
        character = Character.objects.get(name="Aria")
        assert response.url == hub_url(club, character)
        content = client.get(response.url).content.decode()
        assert content.count(HINT) == 1
        assert "No class is set" not in content

    def test_no_class_claims_nothing(self, club, login, player, active_template):
        response = post_step2(login(player), club, background="Soldier")
        character = Character.objects.get(name="Aria")
        assert response.url == hub_url(club, character)
        assert character.starting_equipment_claimed is False

    def test_hint_absent_with_class(self, club, login, player, active_template, fighter_class):
        client = login(player)
        post_step2(client, club, char_class="Fighter")
        character = Character.objects.get(name="Aria")
        assert HINT not in client.get(hub_url(club, character)).content.decode()

    def test_hint_absent_without_template(self, club, login, player):
        client = login(player)
        response = post_step2(client, club)
        assert HINT not in client.get(response.url).content.decode()

    def test_hint_absent_when_claimed(self, club, login, player, active_template):
        client = login(player)
        response = post_step2(client, club)
        Character.objects.filter(name="Aria").update(starting_equipment_claimed=True)
        assert HINT not in client.get(response.url).content.decode()


class TestOptionSummary:
    @pytest.fixture
    def summarized(self, club):
        return CharacterClass.objects.create(
            club=club,
            name="Fighter",
            summary="tough, good with any weapon.",
            is_active=True,
        )

    def get_step2(self, client, club):
        return client.get(guided_details_url(club), {"name": "Aria"})

    @pytest.mark.story("U923")
    def test_json_holds_the_club_line(self, club, login, player, summarized):
        response = self.get_step2(login(player), club)
        assert response.context["option_summaries"]["id_char_class"] == {
            "Fighter": "Fighter: tough, good with any weapon."
        }
        assert "guided-option-summaries" in response.content.decode()

    @pytest.mark.story("U923")
    def test_empty_inactive_and_other_club_options_are_left_out(
        self, club, other_club, login, player, summarized
    ):
        CharacterClass.objects.create(club=club, name="Monk", summary="", is_active=True)
        CharacterClass.objects.create(club=club, name="Rogue", summary="sneaky", is_active=False)
        CharacterClass.objects.create(club=club, name="Other", summary="x", is_active=True)
        CharacterClass.objects.create(
            club=other_club, name="Fighter", summary="other text", is_active=True
        )
        lines = self.get_step2(login(player), club).context["option_summaries"]["id_char_class"]
        assert lines == {"Fighter": "Fighter: tough, good with any weapon."}

    @pytest.mark.story("U923")
    def test_selects_name_the_live_lines(self, club, login, player, summarized):
        content = self.get_step2(login(player), club).content.decode()
        for field in ("char_class", "species", "background"):
            assert f'id="id_{field}_summary"' in content
            assert f"id_{field}_helptext id_{field}_summary" in content
        assert content.count('aria-live="polite"') >= 3
        assert "You can pick this later." in content

    @pytest.mark.story("U923")
    def test_query_count_does_not_grow_with_options(self, club, login, player):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        client = login(player)
        CharacterClass.objects.create(club=club, name="C0", summary="a", is_active=True)
        self.get_step2(client, club)
        with CaptureQueriesContext(connection) as few:
            self.get_step2(client, club)
        for i in range(1, 6):
            CharacterClass.objects.create(club=club, name=f"C{i}", summary="a", is_active=True)
        with CaptureQueriesContext(connection) as many:
            self.get_step2(client, club)
        assert len(many) == len(few)

    @pytest.mark.story("U923")
    def test_full_form_has_no_lines(self, club, login, player, summarized):
        content = login(player).get(create_url(club)).content.decode()
        assert 'data-option-summary="id_char_class"' not in content
        assert 'data-option-summary="id_species"' not in content


@pytest.mark.story("U1090")
class TestNoRulesBackgrounds:
    @pytest.mark.story("U2464")
    @pytest.mark.parametrize(
        ("role", "label", "line"),
        [
            ("player", "adds no bonuses", "adds no bonuses here"),
            ("game_master", "adds no bonuses", "adds no bonuses here"),
            ("club_admin", "no rules data", "has no rules data here"),
        ],
    )
    def test_wording_and_order_by_role(self, club, login, request, role, label, line):
        from character_options.models import Background
        from character_options.services import seed_default_options
        from character_options.srd_seed import seed_srd_features

        seed_default_options(club)
        seed_srd_features(club, editions=("2024",))
        Background.objects.filter(club=club, name="Guard").update(summary="")
        response = login(request.getfixturevalue(role)).get(
            guided_details_url(club), {"name": "Aria"}
        )
        html = response.content.decode()
        assert f">Guard ({label})<" in html
        if role != "club_admin":
            assert "rules data" not in html
        assert line in response.context["option_summaries"]["id_background"]["Guard"]
        labels = re.findall(r"<option[^>]*>([^<]*)</option>", html)
        assert labels.index("Soldier") < labels.index(f"Artisan ({label})")
        assert labels.index(f"Wayfarer ({label})") < labels.index("Other", labels.index("Soldier"))
        flagged = [i for i, text in enumerate(labels) if text.endswith(f"({label})")]
        assert flagged == list(range(flagged[0], flagged[-1] + 1))

    def test_option_is_labelled_and_summary_map_has_the_line(self, club, login, club_admin):
        from character_options.models import Background
        from character_options.services import seed_default_options
        from character_options.srd_seed import seed_srd_features

        seed_default_options(club)
        seed_srd_features(club, editions=("2024",))
        Background.objects.filter(club=club, name="Guard").update(summary="")
        response = login(club_admin).get(guided_details_url(club), {"name": "Aria"})
        html = response.content.decode()
        assert ">Guard (no rules data)<" in html
        assert ">Acolyte (no rules data)<" not in html
        summaries = response.context["option_summaries"]["id_background"]
        assert summaries["Guard"].startswith("Guard: This background has no rules data here.")


@pytest.mark.story("U2469")
class TestCompareLists:
    def step2(self, client, club):
        return client.get(guided_details_url(club), {"name": "Aria"})

    def rows(self, response, title):
        return next(c for c in response.context["compare_lists"] if c["title"] == title)["items"]

    def test_list_shows_every_option_in_select_order(self, club, login, player):
        CharacterClass.objects.create(club=club, name="Fighter", summary="tough.", is_active=True)
        CharacterClass.objects.create(club=club, name="Gunslinger", summary="", is_active=True)
        response = self.step2(login(player), club)
        items = self.rows(response, "Compare the classes")
        select = [v for v, _ in response.context["form"].fields["char_class"].widget.choices]
        assert [i["value"] for i in items] == [v for v in select if v not in ("", OTHER)]
        by_name = {i["name"]: i for i in items}
        assert by_name["Fighter"]["summary"] == "tough."
        assert by_name["Gunslinger"]["summary"] == ""
        content = response.content.decode()
        assert "Compare the classes" in content
        assert "Compare the species" in content
        assert "<details" in content

    def test_badge_only_on_srd_easy_classes(self, club, login, player):
        CharacterClass.objects.create(
            club=club, name="Fighter", summary="tough.", is_active=True, is_srd=True
        )
        CharacterClass.objects.create(
            club=club, name="Rogue", summary="sneaky.", is_active=True, is_srd=False
        )
        CharacterClass.objects.create(
            club=club, name="Wizard", summary="magic.", is_active=True, is_srd=True
        )
        items = {
            i["name"]: i for i in self.rows(self.step2(login(player), club), "Compare the classes")
        }
        assert items["Fighter"]["easy"] is True
        assert items["Rogue"]["easy"] is False
        assert items["Wizard"]["easy"] is False

    def test_custom_option_without_line_shows_name_only(self, club, login, player):
        CharacterClass.objects.create(club=club, name="Gunslinger", summary="", is_active=True)
        content = self.step2(login(player), club).content.decode()
        row = content.split("Gunslinger", 1)[1].split("</li>", 1)[0]
        assert "text-muted" not in row
        assert 'data-pick-value="Gunslinger"' in row

    def test_query_count_is_flat(self, club, login, player, django_assert_max_num_queries):
        client = login(player)
        self.step2(client, club)
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        with CaptureQueriesContext(connection) as few:
            self.step2(client, club)
        for i in range(8):
            CharacterClass.objects.create(club=club, name=f"C{i}", summary="x", is_active=True)
        with CaptureQueriesContext(connection) as many:
            self.step2(client, club)
        assert len(many) == len(few)
