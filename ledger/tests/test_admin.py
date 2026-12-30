"""Test ledger admin changelists and change forms (append-only models)."""

import pytest
from django.urls import reverse

from ledger.models import LedgerEntry, LedgerLine, LootParcel, LootParcelLine


@pytest.mark.django_db
def test_ledgerentry_admin_changelist_and_change(site_admin, login, club, character):
    """LedgerEntry changelist and change form load."""
    entry = LedgerEntry.objects.create(club=club, character=character, kind="award")
    client = login(site_admin)

    url = reverse("admin:ledger_ledgerentry_changelist")
    response = client.get(url)
    assert response.status_code == 200
    assert character.name.encode() in response.content

    url = reverse("admin:ledger_ledgerentry_change", args=[entry.pk])
    response = client.get(url)
    assert response.status_code == 200
    assert character.name.encode() in response.content


@pytest.mark.django_db
def test_ledgerline_admin_changelist_and_change(site_admin, login, club, character, item):
    """LedgerLine changelist and change form load."""
    entry = LedgerEntry.objects.create(club=club, character=character, kind="award")
    line = LedgerLine.objects.create(entry=entry, item=item, quantity=1)
    client = login(site_admin)

    url = reverse("admin:ledger_ledgerline_changelist")
    response = client.get(url)
    assert response.status_code == 200
    assert item.name.encode() in response.content

    url = reverse("admin:ledger_ledgerline_change", args=[line.pk])
    response = client.get(url)
    assert response.status_code == 200
    assert item.name.encode() in response.content


@pytest.mark.django_db
def test_ledgerentry_admin_no_add(site_admin, login):
    """LedgerEntry admin has no add permission (append-only)."""
    client = login(site_admin)
    url = reverse("admin:ledger_ledgerentry_add")
    response = client.get(url)
    assert response.status_code == 403


@pytest.mark.django_db
def test_ledgerline_admin_no_add(site_admin, login):
    """LedgerLine admin has no add permission (append-only)."""
    client = login(site_admin)
    url = reverse("admin:ledger_ledgerline_add")
    response = client.get(url)
    assert response.status_code == 403


@pytest.mark.story("U0000")
@pytest.mark.django_db
def test_lootparcel_admin_pages_are_read_only(site_admin, login, club, item):
    """LootParcel and its lines load; add is 403 and delete does not delete."""
    parcel = LootParcel.objects.create(club=club, name="Goblin hoard")
    line = LootParcelLine.objects.create(parcel=parcel, item=item, quantity=2)
    client = login(site_admin)

    response = client.get(reverse("admin:ledger_lootparcel_changelist"))
    assert response.status_code == 200
    assert b"Goblin hoard" in response.content

    response = client.get(reverse("admin:ledger_lootparcel_change", args=[parcel.pk]))
    assert response.status_code == 200
    assert item.name.encode() in response.content

    assert client.get(reverse("admin:ledger_lootparcel_add")).status_code == 403

    response = client.post(
        reverse("admin:ledger_lootparcel_delete", args=[parcel.pk]), {"post": "yes"}
    )
    assert response.status_code != 302
    assert LootParcel.objects.filter(pk=parcel.pk).exists()

    assert client.get(reverse("admin:ledger_lootparcelline_changelist")).status_code == 200
    response = client.get(reverse("admin:ledger_lootparcelline_change", args=[line.pk]))
    assert response.status_code == 200
    assert client.get(reverse("admin:ledger_lootparcelline_add")).status_code == 403
