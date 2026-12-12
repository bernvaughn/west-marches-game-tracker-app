"""The seed_item_tags catch-up command (story U206 seeding)."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from accounts.club_seeding import seed_new_club
from items.models import Item, ItemTag
from items.tags import SRD_TAG_NAMES

pytestmark = [pytest.mark.django_db]


def run(club, apply=False, all_clubs=False):
    out = StringIO()
    args = ["seed_item_tags"]
    if all_clubs:
        args.append("--all")
    else:
        args += ["--club", club.slug]
    if apply:
        args.append("--apply")
    call_command(*args, stdout=out)
    return out.getvalue()


def tag_state(club):
    """{tag_name: [item_names]} for every tag and its tagged items in the club."""
    result = {}
    for tag in ItemTag.objects.filter(club=club).order_by("name"):
        result[tag.name] = sorted(tag.items.values_list("name", flat=True))
    return result


def test_dry_run_writes_nothing(club):
    """A dry run reports what it would do but writes nothing to the DB."""
    Item.objects.create(club=club, name="Longsword", value_cp=100)
    Item.objects.create(club=club, name="Shield", value_cp=1000)

    before = tag_state(club)
    out = run(club)

    assert "DRY RUN" in out
    assert tag_state(club) == before


def test_apply_creates_tags_and_tags_srd_items(club):
    """Apply creates the ten SRD tags and tags the SRD items."""
    Item.objects.create(club=club, name="Longsword", value_cp=100)
    Item.objects.create(club=club, name="Shield", value_cp=1000)

    out = run(club, apply=True)

    tag_names = set(ItemTag.objects.filter(club=club).values_list("name", flat=True))
    assert set(SRD_TAG_NAMES).issubset(tag_names)

    longsword = Item.objects.get(club=club, name="Longsword")
    assert set(longsword.tags.values_list("name", flat=True)) == {
        "weapon",
        "martial",
        "sword",
        "metal",
    }
    shield = Item.objects.get(club=club, name="Shield")
    assert set(shield.tags.values_list("name", flat=True)) == {
        "shield",
        "armor",
        "metal",
    }
    assert "Tags created:" in out


def test_never_removes_admin_tag(club):
    """An admin-added tag stays after an apply run."""
    seed_new_club(club)
    extra_tag = ItemTag.objects.create(club=club, name="custom-tag")
    longsword = Item.objects.get(club=club, name="Longsword")
    longsword.tags.add(extra_tag)

    before = tag_state(club)
    run(club, apply=True)

    after = tag_state(club)
    assert after == before
    longsword.refresh_from_db()
    assert "custom-tag" in set(longsword.tags.values_list("name", flat=True))


def test_admin_tagged_item_keeps_its_tags(club):
    """An SRD item an admin tagged keeps exactly its tags."""
    seed_new_club(club)
    longsword = Item.objects.get(club=club, name="Longsword")
    custom_tag = ItemTag.objects.create(club=club, name="custom-tag")
    longsword.tags.add(custom_tag)

    before = tag_state(club)
    run(club, apply=True)

    after = tag_state(club)
    assert after == before
    longsword.refresh_from_db()
    tag_names = set(longsword.tags.values_list("name", flat=True))
    assert tag_names == {"weapon", "martial", "sword", "metal", "custom-tag"}


def test_retired_srd_tag_not_assigned(club):
    """A retired SRD tag is not assigned to items by the command."""
    Item.objects.create(club=club, name="Longsword", value_cp=100)
    ItemTag.objects.create(club=club, name="metal", retired=True)

    run(club, apply=True)

    # metal tag stays retired, no duplicate created
    metal_tag = ItemTag.objects.get(club=club, name="metal")
    assert metal_tag.retired is True
    assert ItemTag.objects.filter(club=club, name="metal").count() == 1

    # Longsword should NOT get the retired metal tag
    longsword = Item.objects.get(club=club, name="Longsword")
    tag_names = set(longsword.tags.values_list("name", flat=True))
    assert "metal" not in tag_names
    # But it should still get the other tags
    assert {"weapon", "martial", "sword"}.issubset(tag_names)


def test_second_run_changes_nothing(club):
    """A second apply run tags nothing (idempotent)."""
    seed_new_club(club)

    run(club, apply=True)
    before = tag_state(club)
    out = run(club, apply=True)

    assert tag_state(club) == before
    assert "Items tagged: 0" in out


def test_other_club_untouched(club, other_club):
    """Tagging one club does not affect another club's items or tags."""
    Item.objects.create(club=club, name="Longsword", value_cp=100)
    Item.objects.create(club=other_club, name="Longsword", value_cp=100)

    run(club, apply=True)

    assert ItemTag.objects.filter(club=club).count() == 10
    assert ItemTag.objects.filter(club=other_club).count() == 0
    for item in Item.objects.filter(club=other_club):
        assert item.tags.count() == 0


def test_all_tags_every_club(club, other_club):
    """--all tags every club."""
    Item.objects.create(club=club, name="Longsword", value_cp=100)
    Item.objects.create(club=other_club, name="Longsword", value_cp=100)

    run(club, apply=True, all_clubs=True)

    assert ItemTag.objects.filter(club=club).count() == 10
    assert ItemTag.objects.filter(club=other_club).count() == 10


def test_club_and_all_required(club):
    """Neither --club nor --all is an error."""
    with pytest.raises(CommandError):
        call_command("seed_item_tags", stdout=StringIO())


def test_club_and_all_mutually_exclusive(club):
    """--club and --all together is an error."""
    with pytest.raises(CommandError):
        call_command("seed_item_tags", "--club", club.slug, "--all", stdout=StringIO())


def test_unknown_slug_raises(club):
    """An unknown club slug raises CommandError."""
    with pytest.raises(CommandError):
        call_command("seed_item_tags", "--club", "no-such-club", stdout=StringIO())


def test_new_club_has_item_tags(club):
    """New clubs seeded via seed_new_club have the ten SRD tags plus example enchantment tags."""
    seed_new_club(club)

    tag_names = set(ItemTag.objects.filter(club=club).values_list("name", flat=True))
    assert set(SRD_TAG_NAMES).issubset(tag_names)
    assert {
        "+1",
        "mithral",
        "warning",
        "cursed",
    }.issubset(tag_names)

    longsword = Item.objects.get(club=club, name="Longsword")
    assert set(longsword.tags.values_list("name", flat=True)) == {
        "weapon",
        "martial",
        "sword",
        "metal",
    }
