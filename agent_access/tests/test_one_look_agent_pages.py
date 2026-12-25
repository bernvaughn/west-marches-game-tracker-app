"""One look: agent pages use house dates, the shared empty state and "Colour"."""

import datetime
import re

import pytest
from django.urls import reverse

from agent_access.models import ProposedBatch, ProposedChange
from agent_access.previews import display_date
from agent_access.tests import test_changes_views as _views

fake_kind = _views.fake_kind
make_fake_change = _views.make_fake_change

WHEN = datetime.datetime(2026, 12, 18, 9, 5, tzinfo=datetime.UTC)


@pytest.mark.story("U640")
def test_display_date_cases():
    assert display_date("2026-01-01") == "1 Jan 2026"
    assert display_date(datetime.date(2026, 1, 1)) == "1 Jan 2026"
    assert display_date(None) == ""
    assert display_date("") == ""
    assert display_date("soon") == "soon"


def _body_without_inputs(html):
    html = re.sub(r"<(input|textarea)[^>]*>", "", html)
    html = re.sub(r"(href|value|action|src|data-[\w-]+)=\"[^\"]*\"", "", html)
    return html


@pytest.mark.django_db
@pytest.mark.story("U640")
def test_change_list_and_detail_use_house_dates(club_admin, club, login, make_fake_change):
    change = make_fake_change(payload={"name": "Shop", "description": "2026-01-01"})
    ProposedChange.objects.filter(pk=change.pk).update(created=WHEN)
    client = login(club_admin)
    for url in (
        reverse("agent_access:changes", args=[club.slug]),
        reverse("agent_access:change_detail", args=[club.slug, change.pk]),
    ):
        body = client.get(url).content.decode()
        assert "18 Dec 2026, 09:05" in body or "18 Dec 2026, 9:05" in body
        assert not re.search(r"\d{4}-\d{2}-\d{2}", _body_without_inputs(body))


@pytest.mark.django_db
@pytest.mark.story("U640", "U660")
def test_batch_pages_use_house_dates(game_master, club, login, gm_connection):
    conn, _ = gm_connection
    batch = ProposedBatch.objects.create(
        club=club,
        connection=conn,
        user=game_master,
        date=datetime.date(2026, 12, 18),
        idempotency_key="k1",
    )
    client = login(game_master)
    for name, args in (
        ("agent_access:batches", [club.slug]),
        ("agent_access:batch_detail", [club.slug, batch.pk]),
    ):
        body = client.get(reverse(name, args=args)).content.decode()
        assert "18 Dec 2026" in body
        assert not re.search(r"\b2026-12-18\b", body)


@pytest.mark.django_db
@pytest.mark.story("U660")
def test_empty_batch_inbox_partial_has_no_header_only_table(club, club_admin, gm_connection):
    from django.template.loader import render_to_string

    conn, _ = gm_connection
    batch = ProposedBatch.objects.create(
        club=club,
        connection=conn,
        user=club_admin,
        date=datetime.date(2026, 12, 18),
        idempotency_key="k2",
    )
    html = render_to_string("agent_access/inbox/_batch.html", {"batch": batch, "rows": []})
    assert "wm-empty" in html
    assert "<table" not in html
    assert "18 Dec 2026" in html


@pytest.mark.django_db
@pytest.mark.story("U661")
def test_shop_create_preview_says_colour():
    from django.template.loader import render_to_string

    html = render_to_string(
        "agent_access/changes/preview/shop_create.html",
        {"preview": {"color": "red", "open_date": "1 Jan 2026"}},
    )
    assert "Color<" in html
    assert "Colour" not in html


@pytest.mark.django_db
@pytest.mark.story("U640")
def test_batch_detail_shows_died_date(game_master, club, login, gm_connection, character, item):
    from agent_access.models import ProposedLine

    character.died_on = datetime.date(2026, 12, 1)
    character.save()
    conn, _ = gm_connection
    batch = ProposedBatch.objects.create(
        club=club,
        connection=conn,
        user=game_master,
        date=datetime.date(2026, 12, 18),
        idempotency_key="k3",
    )
    ProposedLine.objects.create(batch=batch, character=character, item=item, quantity=1)
    url = reverse("agent_access:batch_detail", args=[club.slug, batch.pk])
    body = login(game_master).get(url).content.decode()
    assert "Died 1 Dec 2026" in body
