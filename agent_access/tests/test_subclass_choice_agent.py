"""An agent's new class gets the subclass choice, and undo removes it (A83)."""

import pytest
from django.urls import reverse

from accounts.models import Membership, User
from agent_access.services import changes
from agent_access.tokens import create_token
from character_options.models import CharacterClass, OptionFeature, Subclass

pytestmark = [pytest.mark.django_db, pytest.mark.story("A83")]


@pytest.fixture
def admin_connection(club):
    user = User.objects.create_user("agent-admin@example.com", password="pw", display_name="AA")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return create_token(user, club, "Admin agent")[0]


def _post(client, user, view, club, change):
    client.force_login(user)
    url = reverse(f"agent_access:{view}", kwargs={"club_slug": club.slug, "pk": change.pk})
    return client.post(url, {"revision": type(change).objects.get(pk=change.pk).revision})


def _feature(name):
    return OptionFeature.objects.filter(name=name, choice_kind="subclass")


def test_new_class_gets_choice_review_row_and_undo(admin_connection, club, club_admin, client):
    change, _ = changes.propose(
        admin_connection, "character_option_create", {"option_type": "classes", "name": "Pugilist"}
    )
    client.force_login(club_admin)
    url = reverse("agent_access:change_detail", kwargs={"club_slug": club.slug, "pk": change.pk})
    assert "Pugilist Subclass at level 3" in client.get(url).content.decode()

    _post(client, club_admin, "change_approve", club, change)
    feature = _feature("Pugilist Subclass").get()
    assert (feature.level, feature.choice_count, feature.is_active) == (3, 1, True)

    _post(client, club_admin, "change_undo", club, change)
    assert not CharacterClass.objects.filter(name="Pugilist").exists()
    assert not _feature("Pugilist Subclass").exists()


def test_first_subclass_adds_choice(admin_connection, club, club_admin, client):
    klass = CharacterClass.objects.create(club=club, name="Bare")
    change, _ = changes.propose(
        admin_connection, "subclass_create", {"class_id": klass.pk, "name": "Brawler"}
    )
    _post(client, club_admin, "change_approve", club, change)
    assert Subclass.objects.filter(character_class=klass, name="Brawler").exists()
    assert _feature("Bare Subclass").count() == 1


def test_first_subclass_keeps_turned_off_choice_off(admin_connection, club, club_admin, client):
    klass = CharacterClass.objects.create(club=club, name="Bare")
    OptionFeature.objects.create(
        club=club,
        character_class=klass,
        name="Path",
        level=5,
        choice_kind="subclass",
        choice_count=1,
        is_active=False,
    )
    change, _ = changes.propose(
        admin_connection, "subclass_create", {"class_id": klass.pk, "name": "Brawler"}
    )
    _post(client, club_admin, "change_approve", club, change)
    assert not _feature("Bare Subclass").exists()
