"""Guided first character: two short steps that end on the starting gear."""

import pytest
from django.test import override_settings
from django.urls import reverse

from accounts.models import Membership, User
from character_options.models import CharacterClass
from downtime.services import balance
from items.models import Item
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
    @pytest.mark.story("U549")
    def test_get_shows_step1_and_links_to_full_form(self, club, login, player):
        client = login(player)
        response = client.get(guided_url(club))
        assert response.status_code == 200
        content = response.content.decode()
        assert "Step 1 of 3" in content
        assert "Use the full form" in content
        assert create_url(club) in content

    @pytest.mark.story("U549")
    def test_get_progress_bar(self, club, login, player):
        client = login(player)
        response = client.get(guided_url(club))
        assert response.status_code == 200
        content = response.content.decode()
        assert 'role="progressbar"' in content
        assert 'aria-valuenow="1"' in content
        assert 'aria-valuemin="1"' in content
        assert 'aria-valuemax="3"' in content


class TestStep2:
    @pytest.mark.story("U549")
    def test_get_with_name_shows_step2_with_hidden_values(self, club, login, player):
        client = login(player)
        response = client.get(guided_details_url(club), {"name": "Aria", "pronouns": "they/them"})
        assert response.status_code == 200
        content = response.content.decode()
        assert "Step 2 of 3" in content
        assert 'name="name" value="Aria"' in content
        assert 'name="pronouns" value="they/them"' in content
        assert "Creating" in content and "Aria" in content
        assert "Use the full form" in content
        assert create_url(club) in content

    @pytest.mark.story("U549")
    def test_get_with_blank_name_rerenders_step1_with_error(self, club, login, player):
        client = login(player)
        response = client.get(guided_details_url(club), {"name": "", "pronouns": "they/them"})
        assert response.status_code == 200
        content = response.content.decode()
        assert "Step 1 of 3" in content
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

    @pytest.mark.story("U549")
    def test_post_bad_name_rerenders_step1_with_error(self, club, login, player):
        client = login(player)
        response = post_step2(client, club, name="")
        assert response.status_code == 200
        content = response.content.decode()
        assert "Step 1 of 3" in content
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

    @pytest.mark.story("U549")
    def test_routing_no_template_goes_to_sheet(self, club, login, player):
        client = login(player)
        response = post_step2(client, club, name="Aria", char_class="Fighter")
        assert response.status_code == 302
        character = Character.objects.get(name="Aria")
        assert response.url == detail_url(club, character)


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
