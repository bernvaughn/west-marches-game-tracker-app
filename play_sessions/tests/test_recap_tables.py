"""Tests for the per-table recap."""

from datetime import UTC

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from play_sessions import tables
from play_sessions.models import PlaySession, SessionTable, SessionWrapup

pytestmark = [pytest.mark.django_db, pytest.mark.story("U996")]


def _user(email, name, **membership):
    user = User.objects.create_user(email=email, password="pass12345678", display_name=name)
    return user, membership


@pytest.fixture
def world():
    club = Club.objects.create(name="Tbl Club", slug="tbl-club", timezone="America/New_York")
    people = {}
    for key, name, flags in [
        ("gm", "Ann GM", {"is_game_master": True}),
        ("gm2", "Bob GM", {"is_game_master": True}),
        ("admin", "Cy Admin", {"is_club_admin": True}),
        ("guest", "Dee Guest", {}),
    ]:
        user = User.objects.create_user(
            email=f"{key}@test.com", password="pass12345678", display_name=name
        )
        Membership.objects.create(user=user, club=club, **flags)
        people[key] = user
    session = PlaySession.objects.create(
        club=club,
        title="Big Day",
        starts_at=timezone.datetime(2024, 6, 15, 18, 0, tzinfo=UTC),
        gm_notes="Secret notes.",
    )
    default = tables.default_table(session)
    return {"club": club, "session": session, "default": default, **people}


def _edit_url(w):
    return reverse(
        "play_sessions:recap_edit", kwargs={"club_slug": w["club"].slug, "pk": w["session"].pk}
    )


def _detail_url(w):
    return reverse(
        "play_sessions:session_detail", kwargs={"club_slug": w["club"].slug, "pk": w["session"].pk}
    )


def test_gm_saves_own_table_recap(client, world):
    table = SessionTable.objects.create(session=world["session"], gm=world["gm"])
    client.force_login(world["gm"])
    response = client.post(
        _edit_url(world),
        {
            "table": table.pk,
            "recap": "Ann story",
            "gm_notes": "n",
            "gm_notes_seen": "Secret notes.",
        },
    )
    assert response.status_code == 302
    table.refresh_from_db()
    world["session"].refresh_from_db()
    assert table.recap == "Ann story"
    assert world["session"].recap == ""
    page = client.get(_detail_url(world)).content.decode()
    assert "Ann story" in page
    assert "Ann GM" in page


@pytest.mark.parametrize("send_table", [False, True])
def test_default_table_recap_also_writes_session(client, world, send_table):
    client.force_login(world["admin"])
    data = {"recap": "Club story", "gm_notes": "x", "gm_notes_seen": "Secret notes."}
    if send_table:
        data["table"] = world["default"].pk
    client.post(_edit_url(world), data)
    world["default"].refresh_from_db()
    world["session"].refresh_from_db()
    assert world["default"].recap == "Club story"
    assert world["session"].recap == "Club story"


def test_two_recaps_show_headings(client, world):
    world["session"].recap = "Club text"
    world["session"].save()
    SessionTable.objects.create(session=world["session"], gm=world["gm"], recap="Ann text")
    client.force_login(world["admin"])
    page = client.get(_detail_url(world)).content.decode()
    assert "Club table" in page and "Club text" in page
    assert "Ann GM" in page and "Ann text" in page


def test_single_club_recap_has_no_heading(client, world):
    world["session"].recap = "Only club text"
    world["session"].save()
    client.force_login(world["admin"])
    page = client.get(_detail_url(world)).content.decode()
    assert "Only club text" in page
    assert "Club table" not in page


def test_guest_gm_edits_only_own_table(client, world):
    own = SessionTable.objects.create(session=world["session"], gm=world["guest"], gm_is_guest=True)
    other = SessionTable.objects.create(session=world["session"], gm=world["gm2"])
    client.force_login(world["guest"])
    response = client.get(f"{_edit_url(world)}?table={own.pk}")
    assert response.status_code == 200
    body = response.content.decode()
    assert 'id="id_recap"' in body
    assert "id_gm_notes" not in body and "GM notes" not in body
    client.post(_edit_url(world), {"table": own.pk, "recap": "Guest text", "gm_notes": "hack"})
    own.refresh_from_db()
    world["session"].refresh_from_db()
    assert own.recap == "Guest text"
    assert world["session"].gm_notes == "Secret notes."
    for pk in (world["default"].pk, other.pk):
        assert client.get(f"{_edit_url(world)}?table={pk}").status_code == 403
        assert client.post(_edit_url(world), {"table": pk, "recap": "x"}).status_code == 403


def test_guest_blocked_after_wrapup(client, world):
    own = SessionTable.objects.create(session=world["session"], gm=world["guest"], gm_is_guest=True)
    SessionWrapup.objects.create(session=world["session"], table=own, created_by=world["admin"])
    client.force_login(world["guest"])
    assert client.get(f"{_edit_url(world)}?table={own.pk}").status_code == 403


def test_gm_cannot_edit_another_gms_table_but_admin_can(client, world):
    other = SessionTable.objects.create(session=world["session"], gm=world["gm2"])
    client.force_login(world["gm"])
    assert client.post(_edit_url(world), {"table": other.pk, "recap": "x"}).status_code == 403
    client.force_login(world["admin"])
    assert client.post(_edit_url(world), {"table": other.pk, "recap": "Admin"}).status_code == 302
    other.refresh_from_db()
    assert other.recap == "Admin"


def test_table_from_another_session_is_404(client, world):
    other_session = PlaySession.objects.create(
        club=world["club"],
        title="Other",
        starts_at=timezone.datetime(2024, 7, 1, 18, 0, tzinfo=UTC),
    )
    foreign = SessionTable.objects.create(session=other_session, gm=world["gm"])
    client.force_login(world["admin"])
    assert client.get(f"{_edit_url(world)}?table={foreign.pk}").status_code == 404


def test_guest_session_page_has_edit_link_and_no_notes(client, world):
    own = SessionTable.objects.create(session=world["session"], gm=world["guest"], gm_is_guest=True)
    client.force_login(world["guest"])
    page = client.get(_detail_url(world)).content.decode()
    assert "Edit recap" in page
    assert f"?table={own.pk}" in page
    assert "Secret notes." not in page


def test_gm_form_labels_gm_notes_in_caps(client, world):
    client.force_login(world["admin"])
    body = client.get(_edit_url(world)).content.decode()
    assert ">GM notes<" in body
    assert "Gm notes" not in body


def test_viewing_session_page_creates_no_table(client, world):
    SessionTable.objects.filter(session=world["session"]).delete()
    client.force_login(world["guest"])
    assert client.get(_detail_url(world)).status_code == 200
    assert not SessionTable.objects.filter(session=world["session"]).exists()


def test_unchanged_notes_keep_another_gms_newer_notes(client, world):
    table2 = SessionTable.objects.create(session=world["session"], gm=world["gm2"])
    world["session"].gm_notes = "Secret notes.\nB line"
    world["session"].save()
    client.force_login(world["gm"])
    data = {"recap": "A", "gm_notes": "Secret notes.", "gm_notes_seen": "Secret notes."}
    response = client.post(_edit_url(world), data)
    assert response.status_code == 302
    world["session"].refresh_from_db()
    assert world["session"].gm_notes == "Secret notes.\nB line"
    assert table2.pk


def test_single_gm_can_change_notes(client, world):
    client.force_login(world["gm"])
    data = {"recap": "A", "gm_notes": "New\r\nnotes", "gm_notes_seen": "Secret notes."}
    assert client.post(_edit_url(world), data).status_code == 302
    world["session"].refresh_from_db()
    assert world["session"].gm_notes == "New\r\nnotes"


def test_two_gms_changing_notes_refuses_second_save(client, world):
    world["session"].gm_notes = "Secret notes.\nB line"
    world["session"].save()
    client.force_login(world["gm"])
    data = {
        "recap": "A recap",
        "gm_notes": "Secret notes.\nA line",
        "gm_notes_seen": "Secret notes.",
    }
    response = client.post(_edit_url(world), data)
    assert response.status_code == 200
    body = response.content.decode()
    assert "Another GM changed these notes" in body
    assert "B line" in body and "A line" in body
    world["session"].refresh_from_db()
    world["default"].refresh_from_db()
    assert world["session"].gm_notes == "Secret notes.\nB line"
    assert world["default"].recap != "A recap"
    assert response.context["form"]["gm_notes_seen"].value() == "Secret notes.\nB line"
