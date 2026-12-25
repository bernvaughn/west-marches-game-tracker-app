import pytest
from django.urls import reverse

from accounts.club_seeding import seed_new_club
from downtime.models import DowntimeAction
from downtime.starter import seed_odd_jobs
from downtime.tests.test_d2_views import form_data
from items.models import Item

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1054")]


@pytest.fixture
def seeded(club):
    return seed_odd_jobs(club)


def test_seed_creates_one_starter_action(club, seeded):
    assert list(DowntimeAction.objects.filter(club=club)) == [seeded]
    assert seeded.name == "Odd Jobs Around Town"
    assert seeded.cost == 1
    assert seeded.start_date is None and seeded.end_date is None
    assert seeded.is_starter


def test_entries_match_the_table(seeded):
    rows = [(e.weight, e.label, e.flavour, e.coins) for e in seeded.entries.all()]
    assert rows == [
        (10, "A slow day", "One small errand, paid in coppers.", 200),
        (40, "Honest work", "Honest work, honest pay.", 500),
        (25, "Double pay", "A merchant is short-handed and pays double.", 1000),
        (10, "A grateful patron", "You did a favour for someone with deep pockets.", 2500),
        (15, "Paid in stock", "The apothecary pays you in stock.", 5000),
    ]
    assert sum(e.weight for e in seeded.entries.all()) == 100


def test_paid_in_stock_pays_coins_without_potion_item(club):
    action = seed_odd_jobs(club)
    entry = action.entries.get(label="Paid in stock")
    assert entry.coins == 5000
    assert not entry.items.exists()


def test_paid_in_stock_gives_potion_when_club_has_it(club):
    potion = Item.objects.create(club=club, name="Potion of Healing", value_cp=5000)
    entry = seed_odd_jobs(club).entries.get(label="Paid in stock")
    assert entry.coins == 0
    assert [(i.item, i.quantity) for i in entry.items.all()] == [(potion, 1)]


def test_new_club_seeding_creates_the_action(club):
    seed_new_club(club)
    from accounts.starter_content import seed_starter_content

    seed_starter_content(club)
    names = set(
        DowntimeAction.objects.filter(club=club, is_starter=True).values_list("name", flat=True)
    )
    assert names == {
        "Odd Jobs Around Town",
        "The Bricked-Up Door",
        "Night Watch on the Wall",
        "Guard the Salt Wagons",
    }


def test_gm_list_shows_badge_and_player_pages_do_not(login, club, club_admin, player, seeded):
    body = login(club_admin).get(reverse("downtime:actions", args=[club.slug])).content.decode()
    assert "Starter" in body
    for name in ("downtime:play",):
        r = login(player).get(reverse(name, args=[club.slug]))
        assert "Starter" not in r.content.decode()


def test_edit_clears_is_starter(login, club, club_admin, seeded):
    data = form_data(name="Odd Jobs Around Town", **{"entries-TOTAL_FORMS": "0"})
    r = login(club_admin).post(reverse("downtime:action_edit", args=[club.slug, seeded.pk]), data)
    assert r.status_code == 302
    seeded.refresh_from_db()
    assert not seeded.is_starter
