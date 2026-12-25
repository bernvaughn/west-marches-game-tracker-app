import pytest
from django.urls import reverse

from accounts.club_seeding import seed_new_club
from accounts.models import Club, User
from accounts.starter_content import seed_starter_content
from config import plans
from downtime.models import AdventureChoice, DowntimeAction
from downtime.starter import seed_bricked_up_door

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1056")]

NAME = "The Bricked-Up Door"


def _owned(plan):
    owner = User.objects.create_user(f"{plan}@example.com", password="pw", display_name="O")
    owner.plan = plan
    owner.save()
    return Club.objects.create(name="C", slug=f"c-{plan}", owner=owner)


def _seeded():
    club = Club.objects.create(name="D", slug="door")
    seed_new_club(club)
    return club, seed_bricked_up_door(club)


def test_plus_club_gets_adventure_and_free_club_does_not():
    plus, free = _owned(plans.PLUS), _owned(plans.FREE)
    for club in (plus, free):
        seed_new_club(club)
        seed_starter_content(club)
    assert DowntimeAction.objects.filter(club=plus, name=NAME).exists()
    assert not DowntimeAction.objects.filter(club=free, name=NAME).exists()


def test_action_fields():
    club, action = _seeded()
    assert (action.name, action.cost, action.is_starter) == (NAME, 2, True)
    assert action.start_date is None and action.end_date is None
    assert action.description.startswith("The innkeeper's cellar")


def test_wheels_and_gates():
    _, action = _seeded()
    choices = list(AdventureChoice.objects.filter(prompt__action=action).order_by("order"))
    assert [c.label for c in choices] == [
        "Take the bricks out one by one",
        "Put your shoulder to it",
        "Listen at the wall first",
    ]
    assert [(c.gate_kind, c.gate_ability, c.gate_min) for c in choices] == [
        ("", "", None),
        ("ability", "strength", 13),
        ("ability", "wisdom", 13),
    ]
    wheels = [[(e.weight, e.coins) for e in c.outcome.entries.order_by("order")] for c in choices]
    assert wheels == [
        [(10, 800), (45, 2000), (30, 3000), (15, 1500)],
        [(10, 1000), (40, 2800), (35, 2500), (15, 3000)],
        [(10, 1000), (40, 2500), (30, 4000), (20, 0)],
    ]
    assert all(sum(w for w, _ in wheel) == 100 for wheel in wheels)


def test_kit_entry_has_healers_kit():
    _, action = _seeded()
    entries = action.entries.filter(label="A field medic's pack")
    assert entries.count() == 2
    for entry in entries:
        assert [(r.item.name, r.quantity) for r in entry.items.all()] == [("Healer's Kit", 1)]


def test_builder_save_clears_is_starter(login):
    club, action = _seeded()
    admin = User.objects.create_user("a@example.com", password="pw", display_name="A")
    from accounts.models import Membership

    Membership.objects.create(user=admin, club=club, is_club_admin=True)
    client = login(admin)
    url = reverse("downtime:adventure_builder", args=[club.slug, action.pk])
    page = client.get(url)
    assert page.status_code == 200
    response = client.post(url, {"operation": "save", "revision": page.context["revision"]})
    assert response.status_code == 302
    action.refresh_from_db()
    assert action.is_starter is False
