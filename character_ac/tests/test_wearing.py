import pytest

from character_ac import wearing
from character_ac.models import AcChange, CharacterAc, WornItem
from character_ac.tests.factories import give, make_armor, make_shield
from items.models import Item

pytestmark = [pytest.mark.django_db, pytest.mark.story("U730")]


@pytest.fixture
def chain(club, character):
    item = make_armor(club, "Chain Mail", 16, "none")
    give(character, item)
    return item


def test_armor_mark_writes_one_worn_row(character, chain):
    wearing.set_mark(character, chain, "armor", None)
    assert WornItem.objects.filter(character=character, role="armor").count() == 1
    assert list(AcChange.objects.values_list("kind", flat=True)) == ["worn"]


def test_second_armor_replaces_first(club, character, chain):
    plate = make_armor(club, "Plate", 18, "none")
    give(character, plate)
    wearing.set_mark(character, chain, "armor", None)
    wearing.set_mark(character, plate, "armor", None)
    assert list(WornItem.objects.values_list("item__name", flat=True)) == ["Plate"]
    kinds = sorted(AcChange.objects.values_list("kind", flat=True))
    assert kinds == ["removed", "worn", "worn"]


def test_second_shield_replaces_first(club, character):
    one, two = make_shield(club, "A"), make_shield(club, "B")
    give(character, one)
    give(character, two)
    wearing.set_mark(character, one, "shield", None)
    wearing.set_mark(character, two, "shield", None)
    assert list(WornItem.objects.values_list("item__name", flat=True)) == ["B"]


def test_bonus_items_stack(club, character):
    a, b = make_shield(club, "Ring", 1), make_shield(club, "Cloak", 1)
    give(character, a)
    give(character, b)
    wearing.set_mark(character, a, "bonus", None)
    wearing.set_mark(character, b, "bonus", None)
    assert WornItem.objects.filter(role="bonus").count() == 2


def test_same_role_again_writes_nothing(character, chain):
    wearing.set_mark(character, chain, "armor", None)
    wearing.set_mark(character, chain, "armor", None)
    assert AcChange.objects.count() == 1


def test_wrong_role_and_not_held_raise(club, character, chain):
    with pytest.raises(wearing.WearError):
        wearing.set_mark(character, chain, "shield", None)
    other = make_armor(club, "Plate", 18, "none")
    with pytest.raises(wearing.WearError):
        wearing.set_mark(character, other, "armor", None)
    assert not WornItem.objects.exists()
    assert not AcChange.objects.exists()


def test_clear_mark(character, chain):
    wearing.set_mark(character, chain, "armor", None)
    assert wearing.clear_mark(character, chain, None) == "armor"
    assert not WornItem.objects.exists()
    assert AcChange.objects.filter(kind="removed").count() == 1


def test_clear_without_mark_writes_nothing(character, chain):
    assert wearing.clear_mark(character, chain, None) is None
    assert not AcChange.objects.exists()


def test_marking_leaves_method_alone(character, chain):
    wearing.set_mark(character, chain, "armor", None)
    assert not CharacterAc.objects.exists()
    assert Item.objects.filter(pk=chain.pk).exists()
