"""The adventure builder item fields use the shared item picker (U566)."""

import re

import pytest
from django.urls import reverse

from items.models import Item

pytestmark = [pytest.mark.story("U566"), pytest.mark.django_db]


def builder_url(action):
    return reverse("downtime:adventure_builder", args=[action.club.slug, action.pk])


def post(client, url, operation, **fields):
    page = client.get(url)
    assert page.status_code == 200
    return client.post(
        url, {"operation": operation, "revision": page.context["revision"], **fields}
    )


def change(client, url, operation, **fields):
    response = post(client, url, operation, **fields)
    assert response.status_code == 302, response.context and response.context.get("problems")
    return response.url


def gate(client, url, item_id, label="Use item", editor=None):
    return post(
        client,
        editor or f"{url}?choice=new",
        "choice",
        label=label,
        gate_kind="item_id",
        item_id=item_id,
        target="outcome",
    )


def reward_fields(item_id, label="Found item", quantity=1):
    return {
        "label": label,
        "weight": 1,
        "position": 1,
        "form-TOTAL_FORMS": 1,
        "form-INITIAL_FORMS": 0,
        "form-0-item_id": item_id,
        "form-0-quantity": quantity,
    }


def outside_noscript(html):
    return re.sub(r"<noscript>.*?</noscript>", "", html, flags=re.S)


@pytest.fixture
def outcome(login, club_admin, action):
    client = login(club_admin)
    url = builder_url(action)
    target = change(
        client, f"{url}?choice=new", "choice", label="Search", gate_kind="none", target="outcome"
    )
    return client, url, target


def test_forms_render_a_picker_without_every_item(outcome, club):
    client, url, target = outcome
    Item.objects.create(club=club, name="Zebra stripe")
    for page_url in (f"{url}?choice=new", f"{target}&entry=new"):
        html = outside_noscript(client.get(page_url).content.decode())
        assert "data-item-picker" in html
        assert "Zebra stripe" not in html
        assert "<option" not in html or "Zebra" not in html


def test_gate_item_saves_and_reopens_with_name(outcome, club):
    client, url, _ = outcome
    chosen = Item.objects.create(club=club, name="Silver Key")
    assert gate(client, url, chosen.pk, label="Unlock").status_code == 302
    page = client.get(f"{url}?choice=1")
    assert b"Silver Key" in page.content


def test_reward_item_saves_and_reopens_with_name(outcome, club):
    client, _, target = outcome
    chosen = Item.objects.create(club=club, name="Ruby Ring")
    change(client, f"{target}&entry=new", "reward", **reward_fields(chosen.pk))
    assert b"Ruby Ring" in client.get(f"{target}&entry=0").content


def test_validation_error_keeps_chosen_gate_item(login, club_admin, action, club):
    client = login(club_admin)
    url = builder_url(action)
    chosen = Item.objects.create(club=club, name="Silver Key")
    response = gate(client, url, chosen.pk, label="")
    assert response.status_code == 200
    assert "Silver Key" in outside_noscript(response.content.decode())


def test_validation_error_keeps_chosen_reward_item(outcome, club):
    client, _, target = outcome
    chosen = Item.objects.create(club=club, name="Ruby Ring")
    response = post(client, f"{target}&entry=new", "reward", **reward_fields(chosen.pk, quantity=0))
    assert response.status_code == 200
    assert "Ruby Ring" in outside_noscript(response.content.decode())


def test_foreign_and_retired_items_are_refused(outcome, club, other_club):
    client, url, target = outcome
    foreign = Item.objects.create(club=other_club, name="Foreign Blade")
    retired = Item.objects.create(club=club, name="Old Relic", retired=True)
    for bad in (foreign, retired):
        response = gate(client, url, bad.pk)
        assert response.status_code == 200
        assert b"Select a valid choice" in response.content
        assert foreign.name not in response.content.decode()
        response = post(client, f"{target}&entry=new", "reward", **reward_fields(bad.pk))
        assert response.status_code == 200
        assert response.context["reward_items"].errors[0]["item_id"]
        assert foreign.name not in response.content.decode()


def test_retired_item_stays_valid_for_current_gate(outcome, club):
    client, url, _ = outcome
    chosen = Item.objects.create(club=club, name="Silver Key")
    assert gate(client, url, chosen.pk, label="Unlock").status_code == 302
    Item.objects.filter(pk=chosen.pk).update(retired=True)
    response = gate(client, url, chosen.pk, label="Unlock again", editor=f"{url}?choice=1")
    assert response.status_code == 302
