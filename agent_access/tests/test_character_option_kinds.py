"""Tests for the character_option_create and character_option_update change kinds."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds import get as get_kind
from agent_access.models import ProposedChange
from agent_access.services import changes
from agent_access.services.validate import validate_proposal
from agent_access.tokens import create_token
from character_options.models import Background, CharacterClass, Species
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("A70")]


@pytest.fixture
def admin_connection(club):
    from accounts.models import User

    user = User.objects.create_user("agent-admin@example.com", password="pw", display_name="AA")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return create_token(user, club, "Admin agent")[0]


@pytest.fixture
def call_view(client):
    def _call(user, view_name, club_slug, pk, method="post"):
        client.force_login(user)
        url = reverse(f"agent_access:{view_name}", kwargs={"club_slug": club_slug, "pk": pk})
        return (
            client.post(url, {"revision": ProposedChange.objects.get(pk=pk).revision})
            if method == "post"
            else client.get(url)
        )

    return _call


def _errors(kind_key, club, raw):
    with pytest.raises(ChangeInvalid) as exc:
        get_kind(kind_key).validate(club, raw)
    return exc.value.errors


def _propose(connection, kind_key, raw):
    change, _ = changes.propose(connection, kind_key, raw)
    return change


# --- validate: create ---


def test_create_cleans_and_strips(club):
    cleaned = get_kind("character_option_create").validate(
        club, {"option_type": "classes", "name": "  Bard  "}
    )
    assert cleaned == {"option_type": "classes", "name": "Bard"}


def test_create_keeps_sort_order_when_given(club):
    cleaned = get_kind("character_option_create").validate(
        club, {"option_type": "species", "name": "Elf", "sort_order": 0}
    )
    assert cleaned["sort_order"] == 0


@pytest.mark.parametrize(
    "raw,field",
    [
        ({"option_type": "species", "name": "A", "extra": 1}, "unknown"),
        ({"option_type": "races", "name": "A"}, "option_type"),
        ({"option_type": "species"}, "name"),
        ({"option_type": "species", "name": "   "}, "name"),
        ({"option_type": "species", "name": "x" * 61}, "name"),
        ({"option_type": "species", "name": "A", "sort_order": True}, "sort_order"),
        ({"option_type": "species", "name": "A", "sort_order": -1}, "sort_order"),
        ({"option_type": "species", "name": "A", "sort_order": 2147483648}, "sort_order"),
        ({"option_type": "species", "name": "A", "sort_order": "5"}, "sort_order"),
    ],
)
def test_create_rejects(club, raw, field):
    assert field in _errors("character_option_create", club, raw)


def test_create_name_limit_allows_60(club):
    get_kind("character_option_create").validate(club, {"option_type": "species", "name": "x" * 60})


def test_create_duplicate_name_ignores_case(club):
    Species.objects.create(club=club, name="Elf")
    errors = _errors("character_option_create", club, {"option_type": "species", "name": "ELF"})
    assert errors["name"] == "A species named ELF already exists for both editions."


def test_create_same_name_in_other_type_or_club_is_fine(club, other_club):
    Species.objects.create(club=other_club, name="Elf")
    CharacterClass.objects.create(club=club, name="Elf")
    get_kind("character_option_create").validate(club, {"option_type": "species", "name": "Elf"})


def test_create_lists_every_problem(club):
    errors = _errors(
        "character_option_create",
        club,
        {"option_type": "nope", "name": "", "sort_order": True, "extra": 1},
    )
    assert set(errors) == {"unknown", "option_type", "name", "sort_order"}


# --- validate: update ---


def test_update_keeps_only_given_fields(club):
    option = Species.objects.create(club=club, name="Elf", sort_order=10)
    cleaned = get_kind("character_option_update").validate(
        club, {"option_type": "species", "option_id": option.pk, "is_active": False}
    )
    assert cleaned == {"option_type": "species", "option_id": option.pk, "is_active": False}


def test_update_case_only_rename_is_allowed(club):
    option = Species.objects.create(club=club, name="elf")
    cleaned = get_kind("character_option_update").validate(
        club, {"option_type": "species", "option_id": option.pk, "name": "Elf"}
    )
    assert cleaned["name"] == "Elf"


def test_update_name_taken_by_other(club):
    Species.objects.create(club=club, name="Elf")
    option = Species.objects.create(club=club, name="Orc")
    errors = _errors(
        "character_option_update",
        club,
        {"option_type": "species", "option_id": option.pk, "name": "elf"},
    )
    assert "name" in errors


def test_update_other_club_id_reads_as_missing(club, other_club):
    other = Species.objects.create(club=other_club, name="Elf")
    errors = _errors(
        "character_option_update",
        club,
        {"option_type": "species", "option_id": other.pk, "name": "X"},
    )
    assert errors["option_id"] == f"No species with id {other.pk} in this club."


@pytest.mark.parametrize("option_id", ["1", True, None, 1.5])
def test_update_bad_option_id(club, option_id):
    errors = _errors(
        "character_option_update",
        club,
        {"option_type": "species", "option_id": option_id, "name": "X"},
    )
    assert "option_id" in errors


def test_update_needs_a_field_and_a_change(club):
    option = Species.objects.create(club=club, name="Elf", sort_order=5)
    base = {"option_type": "species", "option_id": option.pk}
    assert "fields" in _errors("character_option_update", club, base)
    same = {**base, "name": "Elf", "sort_order": 5, "is_active": True}
    assert _errors("character_option_update", club, same)["fields"] == "Nothing would change."


def test_update_bad_values_listed_together(club):
    option = Species.objects.create(club=club, name="Elf")
    errors = _errors(
        "character_option_update",
        club,
        {
            "option_type": "species",
            "option_id": option.pk,
            "name": "",
            "sort_order": -3,
            "is_active": "yes",
        },
    )
    assert set(errors) == {"name", "sort_order", "is_active"}


# --- gate ---


def test_gm_connection_refused_in_propose(gm_connection):
    with pytest.raises(ChangeInvalid, match="club admin"):
        changes.propose(
            gm_connection[0], "character_option_create", {"option_type": "species", "name": "Elf"}
        )
    assert not ProposedChange.objects.exists()


def test_gm_connection_refused_in_validate_with_other_errors(gm_connection):
    result = validate_proposal(
        gm_connection[0], "character_option_create", {"option_type": "bad", "name": "Elf"}
    )
    assert result["valid"] is False
    assert any("club admin" in e for e in result["errors"])
    assert any("option_type" in e for e in result["errors"])


def test_admin_connection_succeeds(admin_connection):
    result = validate_proposal(
        admin_connection, "character_option_create", {"option_type": "species", "name": "Elf"}
    )
    assert result["valid"] is True
    change = _propose(
        admin_connection, "character_option_create", {"option_type": "species", "name": "Elf"}
    )
    assert change.status == ProposedChange.Status.PENDING


# --- approve and undo through the admin views ---


def test_create_approve_and_undo(admin_connection, club, club_admin, call_view):
    existing = Species.objects.create(club=club, name="Human", sort_order=30)
    change = _propose(
        admin_connection, "character_option_create", {"option_type": "species", "name": "Elf"}
    )
    resp = call_view(club_admin, "change_detail", club.slug, change.pk, method="get")
    assert resp.status_code == 200
    assert "End of list" in resp.content.decode()

    call_view(club_admin, "change_approve", club.slug, change.pk)
    elf = Species.objects.get(club=club, name="Elf")
    assert elf.sort_order == existing.sort_order + 10

    call_view(club_admin, "change_undo", club.slug, change.pk)
    assert not Species.objects.filter(name="Elf").exists()


def test_create_with_sort_order(admin_connection, club, club_admin, call_view):
    change = _propose(
        admin_connection,
        "character_option_create",
        {"option_type": "backgrounds", "name": "Sage", "sort_order": 5},
    )
    call_view(club_admin, "change_approve", club.slug, change.pk)
    assert Background.objects.get(club=club, name="Sage").sort_order == 5


def test_update_rename_reorder_deactivate_and_undo(
    admin_connection, club, club_admin, call_view, player
):
    option = Species.objects.create(club=club, name="Elf", sort_order=10)
    character = Character.objects.create(
        club=club,
        owner=Membership.objects.get(user=player, club=club),
        name="Aria",
        species="Elf",
        species_option=option,
    )
    change = _propose(
        admin_connection,
        "character_option_update",
        {
            "option_type": "species",
            "option_id": option.pk,
            "name": "High Elf",
            "sort_order": 99,
            "is_active": False,
        },
    )
    page = call_view(club_admin, "change_detail", club.slug, change.pk, method="get")
    body = page.content.decode()
    assert "Elf" in body and "High Elf" in body and "99" in body

    call_view(club_admin, "change_approve", club.slug, change.pk)
    option.refresh_from_db()
    character.refresh_from_db()
    assert (option.name, option.sort_order, option.is_active) == ("High Elf", 99, False)
    assert character.species == "High Elf"

    call_view(club_admin, "change_undo", club.slug, change.pk)
    option.refresh_from_db()
    character.refresh_from_db()
    assert (option.name, option.sort_order, option.is_active) == ("Elf", 10, True)
    assert character.species == "Elf"


def test_reactivate(admin_connection, club, club_admin, call_view):
    option = Species.objects.create(club=club, name="Elf", is_active=False)
    change = _propose(
        admin_connection,
        "character_option_update",
        {"option_type": "species", "option_id": option.pk, "is_active": True},
    )
    call_view(club_admin, "change_approve", club.slug, change.pk)
    option.refresh_from_db()
    assert option.is_active is True


def test_stale_apply_refused(admin_connection, club, club_admin, call_view):
    option = Species.objects.create(club=club, name="Elf")
    change = _propose(
        admin_connection,
        "character_option_update",
        {"option_type": "species", "option_id": option.pk, "name": "Wood Elf"},
    )
    Species.objects.filter(pk=option.pk).update(sort_order=77)
    call_view(club_admin, "change_approve", club.slug, change.pk)
    change.refresh_from_db()
    option.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    assert option.name == "Elf"


def test_apply_refused_when_name_taken_meanwhile(admin_connection, club, club_admin, call_view):
    option = Species.objects.create(club=club, name="Elf")
    change = _propose(
        admin_connection,
        "character_option_update",
        {"option_type": "species", "option_id": option.pk, "name": "Wood Elf"},
    )
    Species.objects.create(club=club, name="wood elf")
    call_view(club_admin, "change_approve", club.slug, change.pk)
    option.refresh_from_db()
    assert option.name == "Elf"


def test_undo_create_refused_when_used(admin_connection, club, club_admin, call_view, player):
    change = _propose(
        admin_connection, "character_option_create", {"option_type": "species", "name": "Elf"}
    )
    call_view(club_admin, "change_approve", club.slug, change.pk)
    elf = Species.objects.get(club=club, name="Elf")
    Character.objects.create(
        club=club,
        owner=Membership.objects.get(user=player, club=club),
        name="Aria",
        species="Elf",
        species_option=elf,
    )
    call_view(club_admin, "change_undo", club.slug, change.pk)
    change.refresh_from_db()
    assert Species.objects.filter(pk=elf.pk).exists()
    assert change.status == ProposedChange.Status.APPROVED


def test_undo_update_refused_when_old_name_taken(admin_connection, club, club_admin, call_view):
    option = Species.objects.create(club=club, name="Elf")
    change = _propose(
        admin_connection,
        "character_option_update",
        {"option_type": "species", "option_id": option.pk, "name": "Wood Elf"},
    )
    call_view(club_admin, "change_approve", club.slug, change.pk)
    Species.objects.create(club=club, name="Elf")
    call_view(club_admin, "change_undo", club.slug, change.pk)
    option.refresh_from_db()
    assert option.name == "Wood Elf"


def test_undo_update_refused_when_edited_after_approval(
    admin_connection, club, club_admin, call_view
):
    option = Species.objects.create(club=club, name="Elf")
    change = _propose(
        admin_connection,
        "character_option_update",
        {"option_type": "species", "option_id": option.pk, "name": "Wood Elf"},
    )
    call_view(club_admin, "change_approve", club.slug, change.pk)
    Species.objects.filter(pk=option.pk).update(sort_order=1234)
    call_view(club_admin, "change_undo", club.slug, change.pk)
    option.refresh_from_db()
    assert option.name == "Wood Elf"
