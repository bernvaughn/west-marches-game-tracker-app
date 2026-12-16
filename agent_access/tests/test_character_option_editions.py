"""Edition input for the character option change kinds (A84, A89)."""

import pytest

from accounts.models import Membership, User
from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds import get as get_kind
from agent_access.change_kinds.bundle import flat_to_children, propose_bundle
from agent_access.models import ProposedChange
from agent_access.services import changes
from agent_access.tokens import create_token
from character_options.models import CharacterClass, OptionFeature, Species, Subclass
from player_characters.models import Character

pytestmark = pytest.mark.django_db

CREATE = "character_option_create"
UPDATE = "character_option_update"


@pytest.fixture
def admin(club):
    user = User.objects.create_user("ed-admin@example.com", password="pw", display_name="Ed")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return user


@pytest.fixture
def conn(admin, club):
    return create_token(admin, club, "Ed agent")[0]


def _errors(kind, club, raw):
    with pytest.raises(ChangeInvalid) as exc:
        get_kind(kind).validate(club, raw)
    return exc.value.errors


def _propose(conn, kind, raw):
    return changes.propose(conn, kind, raw)[0]


@pytest.mark.story("A84")
@pytest.mark.parametrize("slug", ["species", "classes", "backgrounds"])
def test_create_2024_option(conn, admin, club, slug):
    change = _propose(conn, CREATE, {"option_type": slug, "name": "Psion", "edition": "2024"})
    changes.approve(change, admin)
    from character_options.kinds import KINDS

    assert KINDS[slug].model.objects.get(club=club, name="Psion").edition == "2024"


@pytest.mark.story("A84")
def test_create_bad_edition_and_default(conn, admin, club):
    raw = {"option_type": "species", "name": "Psion", "edition": "2030"}
    assert "edition" in _errors(CREATE, club, raw)
    change = _propose(conn, CREATE, {"option_type": "species", "name": "Psion"})
    changes.approve(change, admin)
    assert Species.objects.get(club=club, name="Psion").edition == ""


@pytest.mark.story("A84")
def test_update_edition_applies_and_undoes(conn, admin, club):
    option = Species.objects.create(club=club, name="Elf", edition="2024")
    change = _propose(
        conn, UPDATE, {"option_type": "species", "option_id": option.pk, "edition": ""}
    )
    changes.approve(change, admin)
    option.refresh_from_db()
    assert option.edition == ""
    changes.undo(change, admin)
    option.refresh_from_db()
    assert option.edition == "2024"


@pytest.mark.story("A84")
def test_same_name_refused_in_other_edition(conn, club):
    CharacterClass.objects.create(club=club, name="Fighter", edition="2014")
    errors = _errors(CREATE, club, {"option_type": "classes", "name": "Fighter", "edition": "2024"})
    assert errors["name"] == "A class named Fighter already exists for 2014 rules."
    CharacterClass.objects.create(club=club, name="Rogue")
    other = CharacterClass.objects.create(club=club, name="Monk", edition="2024")
    errors = _errors(
        UPDATE, club, {"option_type": "classes", "option_id": other.pk, "name": "rogue"}
    )
    assert errors["name"] == "A class named rogue already exists for both editions."


@pytest.mark.story("A84")
def test_pending_clash(conn, club):
    _propose(conn, CREATE, {"option_type": "species", "name": "Psion", "edition": "2024"})
    with pytest.raises(ChangeInvalid, match="pending proposal"):
        _propose(conn, CREATE, {"option_type": "species", "name": "psion", "edition": "2014"})
    _propose(conn, CREATE, {"option_type": "classes", "name": "Psion"})


@pytest.mark.story("A84")
def test_coverage_refused(conn, admin, club):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    OptionFeature.objects.create(club=club, character_class=cls, name="Second Wind")
    raw = {"option_type": "classes", "option_id": cls.pk, "edition": "2024"}
    assert "Second Wind (both editions)" in _errors(UPDATE, club, raw)["edition"]
    sub = Subclass.objects.create(club=club, character_class=cls, name="Champion", edition="2014")
    cls2 = CharacterClass.objects.create(club=club, name="Rogue", edition="2014")
    Subclass.objects.create(club=club, character_class=cls2, name="Thief", edition="2014")
    assert "edition" in _errors(UPDATE, club, {**raw, "option_id": cls2.pk})
    sub.delete()
    # Changing to both always passes.
    get_kind(UPDATE).validate(club, {**raw, "option_id": cls2.pk, "edition": ""})


@pytest.mark.story("A84")
def test_coverage_checked_again_on_apply(conn, admin, club):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    change = _propose(
        conn, UPDATE, {"option_type": "classes", "option_id": cls.pk, "edition": "2024"}
    )
    OptionFeature.objects.create(club=club, character_class=cls, name="Second Wind")
    with pytest.raises(ChangeInvalid) as exc:
        changes.approve(change, admin)
    assert "edition" in exc.value.errors


@pytest.mark.story("A89")
def test_warning_counts_hidden_characters(conn, club, player):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    owner = Membership.objects.get(user=player, club=club)
    Character.objects.create(
        club=club, owner=owner, name="Old", class_option=cls, rules_edition="2014"
    )
    Character.objects.create(
        club=club, owner=owner, name="New", class_option=cls, rules_edition="2024"
    )
    change = _propose(
        conn, UPDATE, {"option_type": "classes", "option_id": cls.pk, "edition": "2024"}
    )
    warn = get_kind(UPDATE).warnings(change)
    assert len(warn) == 1 and warn[0].startswith("1 character on 2014 rules")
    plain = _propose(conn, UPDATE, {"option_type": "classes", "option_id": cls.pk, "name": "Champ"})
    assert get_kind(UPDATE).warnings(plain) == []


@pytest.mark.story("A84")
def test_bundle_child_edition(conn, admin, club):
    flat = {
        "character_options": [
            {"kind": CREATE, "option_type": "classes", "name": "Psion", "edition": "2024"}
        ]
    }
    parent, _ = propose_bundle(conn, flat_to_children(flat))
    changes.approve(parent, admin)
    assert CharacterClass.objects.get(club=club, name="Psion").edition == "2024"


@pytest.mark.story("A84")
def test_old_stored_proposals_approve_and_undo(conn, admin, club):
    option = Species.objects.create(club=club, name="Elf", sort_order=5)
    old_before = {
        "option_type": "species",
        "option_id": option.pk,
        "name": "Elf",
        "sort_order": 5,
        "is_active": True,
    }
    update = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind=UPDATE,
        payload={"option_type": "species", "option_id": option.pk, "name": "Elven"},
        before=old_before,
    )
    changes.approve(update, admin)
    option.refresh_from_db()
    assert option.name == "Elven"
    changes.undo(update, admin)
    option.refresh_from_db()
    assert option.name == "Elf"

    created = Species.objects.create(club=club, name="Gnome")
    create = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind=CREATE,
        status=ProposedChange.Status.APPROVED,
        payload={"option_type": "species", "name": "Gnome"},
        applied={
            "option_type": "species",
            "option_id": created.pk,
            "name": "Gnome",
            "sort_order": created.sort_order,
            "is_active": True,
        },
    )
    changes.undo(create, admin)
    assert not Species.objects.filter(pk=created.pk).exists()
