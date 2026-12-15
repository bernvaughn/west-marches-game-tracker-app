"""The catalogue item limit by plan (U379, U380, U390)."""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from accounts.plan_limits import LimitReached
from config import plans
from items.enchanting import get_or_create_generated_item
from items.models import Item
from items.tests.factories import make_enchantment
from items.tests.test_u93_magic_type import data
from player_characters.models import Character
from player_items.models import PlayerItem

pytestmark = pytest.mark.django_db
LIMIT = plans.LIMITS[plans.FREE]["items"]


@pytest.fixture
def free_club(club):
    owner = get_user_model().objects.create_user(
        email="owner@example.com", password="x", plan=plans.FREE
    )
    club.owner = owner
    club.save()
    return club


def fill(club, n, retired=0):
    Item.objects.bulk_create(
        [Item(club=club, name=f"Filler {i}", retired=i < retired) for i in range(n)]
    )


def url(name, club, *args):
    return reverse(f"items:{name}", args=[club.slug, *args])


@pytest.mark.story("U379")
def test_create_allowed_at_249_refused_at_250(free_club, login, club_admin):
    fill(free_club, LIMIT - 1)
    c = login(club_admin)
    assert c.post(url("create", free_club), data(name="Last")).status_code == 302
    assert Item.objects.filter(club=free_club).count() == LIMIT
    resp = c.post(url("create", free_club), data(name="Over"))
    assert resp.status_code == 200
    body = resp.content.decode()
    assert "See the plans" in body and 'href="/plans/"' in body
    assert Item.objects.filter(club=free_club).count() == LIMIT


@pytest.mark.story("U379")
def test_retired_item_frees_a_slot(free_club, login, club_admin):
    fill(free_club, LIMIT, retired=1)
    resp = login(club_admin).post(url("create", free_club), data(name="Fits"))
    assert resp.status_code == 302


@pytest.mark.story("U379")
def test_restore_refused_at_limit_allowed_below(free_club, login, club_admin):
    fill(free_club, LIMIT + 1, retired=1)
    retired = Item.objects.get(club=free_club, name="Filler 0")
    c = login(club_admin)
    c.post(url("restore", free_club, retired.pk))
    retired.refresh_from_db()
    assert retired.retired is True
    Item.objects.filter(club=free_club, name="Filler 1").update(retired=True)
    c.post(url("restore", free_club, retired.pk))
    retired.refresh_from_db()
    assert retired.retired is False


@pytest.mark.story("U379")
def test_generated_item_limit(free_club):
    base = Item.objects.create(club=free_club, name="Longsword", value_cp=1500)
    ench = make_enchantment(free_club, flat_cp=1000)
    ench2 = make_enchantment(free_club, name_pattern="{base} +2", flat_cp=2000)
    fill(free_club, LIMIT - 2)
    first = get_or_create_generated_item(base, ench)
    assert first.pk
    with pytest.raises(LimitReached):
        get_or_create_generated_item(base, ench2)
    assert get_or_create_generated_item(base, ench) == first


@pytest.mark.story("U379")
def test_picker_resolve_returns_422_at_limit(free_club, login, club_admin):
    base = Item.objects.create(club=free_club, name="Longsword", value_cp=1500)
    ench = make_enchantment(free_club, flat_cp=1000)
    fill(free_club, LIMIT - 1)
    resp = login(club_admin).post(
        url("picker_enchantment_resolve", free_club, ench.pk), {"base": base.pk}
    )
    assert resp.status_code == 422
    assert "plan's limit" in resp.json()["error"]


@pytest.mark.story("U379")
@pytest.mark.parametrize("filled,allowed", [(LIMIT - 1, True), (LIMIT, False)])
def test_promote_limit(free_club, login, club_admin, player, filled, allowed):
    owner = free_club.memberships.get(user=player)
    character = Character.objects.create(club=free_club, owner=owner, name="Aria")
    PlayerItem.objects.create(club=free_club, character=character, name="Potion", quantity=1)
    fill(free_club, filled)
    resp = login(club_admin).post(
        reverse("player_items:promote", args=[free_club.slug, "potion"]),
        {"name": "Potion", "quantity_factor": 1},
    )
    created = Item.objects.filter(club=free_club, name="Potion").exists()
    assert created is allowed
    if not allowed:
        assert resp.status_code == 200
        assert "See the plans" in resp.content.decode()


@pytest.mark.story("U379")
def test_spell_scroll_import_over_limit_creates_nothing(free_club, login, club_admin):
    fill(free_club, LIMIT - 1)
    form = {"import_1": "on", "price_1": "50"}
    resp = login(club_admin).post(url("spell_scrolls", free_club), form)
    assert resp.status_code == 400
    assert "See the plans" in resp.content.decode()
    assert Item.objects.filter(club=free_club).count() == LIMIT - 1


@pytest.mark.story("U379")
def test_spell_scroll_import_with_room_works(free_club, login, club_admin):
    resp = login(club_admin).post(url("spell_scrolls", free_club), {"import_1": "on"})
    assert resp.status_code == 302
    assert Item.objects.filter(club=free_club).count() > 1


@pytest.mark.story("U380")
def test_over_limit_club_can_still_edit_and_retire(free_club, login, club_admin):
    fill(free_club, LIMIT + 50)
    item = Item.objects.get(club=free_club, name="Filler 60")
    c = login(club_admin)
    assert c.post(url("edit", free_club, item.pk), data(name="Renamed")).status_code == 302
    c.post(url("retire", free_club, item.pk))
    item.refresh_from_db()
    assert item.name == "Renamed" and item.retired is True


@pytest.mark.story("U390")
def test_sandbox_club_has_no_item_limit(free_club, login, club_admin, django_user_model):
    from sandbox.models import DemoSandbox

    visitor = django_user_model.objects.create_user(email="v@example.com", password="x")
    DemoSandbox.objects.create(slot=1, club=free_club, visitor=visitor)
    fill(free_club, LIMIT)
    assert login(club_admin).post(url("create", free_club), data(name="More")).status_code == 302


@pytest.mark.story("U379")
def test_seeding_is_not_limited(free_club):
    from accounts.club_seeding import seed_new_club

    seed_new_club(free_club)
