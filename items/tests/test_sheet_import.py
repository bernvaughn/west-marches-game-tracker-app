"""Item CSV import: parse, preview, confirm and the plan limit (U600, U601)."""

import csv
import io

import pytest
from django.core import signing
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from accounts.models import Club
from core.csv_cells import safe_cell
from items import sheet_columns, sheet_import
from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item, make_item_tag
from items.tests.test_item_limit import LIMIT, fill, free_club  # noqa: F401

pytestmark = pytest.mark.django_db


def make_item(club, name, **kw):
    return Item.objects.create(club=club, name=name, **kw)


def build(rows, header=None):
    header = header or ["id", "name", "rarity", "value_gp", "weight_lb", "tags"]
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(header)
    writer.writerows(rows)
    return out.getvalue()


def url(club):
    return reverse("items:sheet_import_csv", args=[club.slug])


def upload(client, club, text, name="items.csv"):
    f = SimpleUploadedFile(name, text.encode("utf-8"), content_type="text/csv")
    return client.post(url(club), {"file": f})


def signed(club, text):
    return signing.dumps(
        {"club": club.pk, "text": text}, salt=sheet_import.SIGN_SALT, compress=True
    )


@pytest.mark.story("U600")
def test_export_round_trips_with_no_change(club):
    tag = make_item_tag(club, "magic")
    a = make_item(club, "Rope", value_cp=100, weight_hundredth_lb=500, rarity="common")
    a.tags.add(tag)
    make_item(club, "=Odd", description="=1+1", value_cp=5)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(sheet_columns.COLUMNS)
    items = Item.objects.filter(club=club).prefetch_related("tags")
    for item in items:
        writer.writerow([safe_cell(c) for c in sheet_columns.export_row(item)])
    plan = sheet_import.parse_upload(club, "﻿" + out.getvalue())
    assert not plan.adds and not plan.changes and not plan.errors
    assert [s.reason for s in plan.skips] == [sheet_import.NO_CHANGE] * 2


@pytest.mark.story("U600")
def test_adds_changes_skips_errors(club):
    rope = make_item(club, "Rope", value_cp=100)
    make_item(club, "Lamp", value_cp=50)
    make_item_tag(club, "tool")
    text = build(
        [
            [rope.pk, "Rope", "rare", "2.5", "1", "tool"],
            ["", "lamp", "", "0.5", "", ""],
            ["", "Torch", "common", "0.01", "0.5", ""],
            ["", "Bad", "shiny", "x", "", "nope"],
        ]
    )
    plan = sheet_import.parse_upload(club, text)
    assert [a.name for a in plan.adds] == ["Torch"]
    assert plan.adds[0].row == 4
    change = plan.changes[0]
    assert change.row == 2 and change.item == rope
    assert ("value_gp", "1.00 gp", "2.50 gp") in change.diffs
    assert ("tags", "—", "tool") in change.diffs
    assert [s.row for s in plan.skips] == [3]
    assert {(e.row, e.column) for e in plan.errors} == {
        (5, "rarity"),
        (5, "value_gp"),
        (5, "tags"),
    }
    assert not plan.ok


@pytest.mark.story("U600")
def test_matching_rules(club):
    other = Club.objects.create(name="Other", slug="other")
    foreign = make_item(other, "Foreign")
    make_item(club, "Twin")
    make_item(club, "twin")
    mine = make_item(club, "Mine", value_cp=1)
    text = build(
        [
            [foreign.pk, "Foreign", "", "1", "", ""],
            ["", "TWIN", "", "1", "", ""],
            [mine.pk, "whatever", "", "2", "", ""],
            [mine.pk, "Mine", "", "3", "", ""],
            ["", "New", "", "1", "", ""],
            ["", "new", "", "1", "", ""],
        ]
    )
    plan = sheet_import.parse_upload(club, text)
    msgs = {(e.row, e.column): e.message for e in plan.errors}
    assert "No item with id" in msgs[(2, "id")]
    assert "Add the id column" in msgs[(3, "name")]
    assert "Row 4 already" in msgs[(5, "id")]
    assert "Row 6 already" in msgs[(7, "name")]
    assert plan.changes[0].item == mine


@pytest.mark.story("U600")
def test_generated_item_skipped_and_stacked_add_refused(club):
    base = make_item(club, "Sword", value_cp=10)
    gen = make_generated_item(base, make_enchantment(club))
    text = build(
        [[gen.pk, gen.name, "", "9", "", ""], ["", "Arrow", "", "1", "", ""]],
        header=["id", "name", "rarity", "value_gp", "weight_lb", "tags"],
    )
    plan = sheet_import.parse_upload(club, text)
    assert plan.skips[0].reason == sheet_columns.GENERATED_REASON
    text = build(
        [["Arrow", "1", "20", "arrow"]], header=["name", "value_gp", "weight_units", "unit_name"]
    )
    plan = sheet_import.parse_upload(club, text)
    assert plan.errors and plan.errors[0].column == "unit_name"


@pytest.mark.story("U600")
@pytest.mark.parametrize(
    "text",
    [
        "",
        "id,rarity\n1,rare\n",
        "name,name\nA,B\n",
        "name\n",
        "name\n" + "x\n" * 2001,
    ],
)
def test_file_errors(club, text):
    plan = sheet_import.parse_upload(club, text)
    assert plan.file_error and not plan.ok


@pytest.mark.story("U600")
def test_bad_encoding_and_size(club, login, club_admin):
    c = login(club_admin)
    f = SimpleUploadedFile("a.csv", b"name\n\xff\xfe\n")
    assert c.post(url(club), {"file": f}).status_code == 400
    big = SimpleUploadedFile("a.csv", b"name\n" + b"x" * sheet_import.MAX_BYTES)
    assert c.post(url(club), {"file": big}).status_code == 400


@pytest.mark.story("U600")
def test_get_shows_form_and_link(club, login, club_admin):
    resp = login(club_admin).get(url(club))
    body = resp.content.decode()
    assert resp.status_code == 200
    assert "Upload and preview" in body
    assert reverse("items:sheet_export_csv", args=[club.slug]) in body


@pytest.mark.story("U600")
def test_preview_saves_nothing_and_confirm_saves_all(club, login, club_admin):
    rope = make_item(club, "Rope", value_cp=100)
    c = login(club_admin)
    text = build([[rope.pk, "Rope", "", "3", "", ""], ["", "Torch", "", "1", "", ""]])
    resp = upload(c, club, text)
    body = resp.content.decode()
    assert resp.status_code == 200
    assert "1 to add, 1 to change" in body and "Torch" in body
    assert not Item.objects.filter(name="Torch").exists()
    resp = c.post(url(club), {"confirm": "1", "signed": signed(club, text)}, follow=True)
    assert "Added 1 item and changed 1." in resp.content.decode()
    rope.refresh_from_db()
    assert rope.value_cp == 300 and Item.objects.filter(name="Torch").exists()


@pytest.mark.story("U600")
def test_one_error_saves_nothing(club, login, club_admin):
    rope = make_item(club, "Rope", value_cp=100)
    text = build([[rope.pk, "Rope", "", "3", "", ""], ["", "Bad", "", "zz", "", ""]])
    resp = login(club_admin).post(url(club), {"confirm": "1", "signed": signed(club, text)})
    assert resp.status_code == 400
    rope.refresh_from_db()
    assert rope.value_cp == 100 and not Item.objects.filter(name="Bad").exists()


@pytest.mark.story("U600")
def test_tampered_or_foreign_signature_refused(club, login, club_admin):
    other = Club.objects.create(name="Other", slug="other")
    text = build([["", "Torch", "", "1", "", ""]])
    c = login(club_admin)
    good = signed(club, text)
    for bad in (good[:-2] + "xx", signed(other, text), ""):
        resp = c.post(url(club), {"confirm": "1", "signed": bad})
        assert resp.status_code == 400
        assert "expired or was changed" in resp.content.decode()
    assert not Item.objects.filter(name="Torch").exists()


@pytest.mark.story("U600")
def test_header_link_for_admin_only(club, login, club_admin, game_master):
    index = reverse("items:index", args=[club.slug])
    assert "Import CSV" in login(club_admin).get(index).content.decode()
    assert "Import CSV" not in login(game_master).get(index).content.decode()


@pytest.mark.story("U600")
def test_gm_and_player_refused(club, login, game_master, player):
    for user in (game_master, player):
        c = login(user)
        assert c.get(url(club)).status_code == 403
        assert c.post(url(club), {}).status_code == 403


@pytest.mark.story("U601")
def test_plan_limit_blocks_adds(free_club, login, club_admin):  # noqa: F811
    fill(free_club, LIMIT - 1)
    text = build([["", "One", "", "1", "", ""], ["", "Two", "", "1", "", ""]])
    c = login(club_admin)
    body = upload(c, free_club, text).content.decode()
    assert "See the plans" in body and "Save " not in body
    resp = c.post(url(free_club), {"confirm": "1", "signed": signed(free_club, text)})
    assert resp.status_code == 400
    assert Item.objects.filter(club=free_club).count() == LIMIT - 1


@pytest.mark.story("U601")
def test_changes_work_at_the_limit(free_club, login, club_admin):  # noqa: F811
    fill(free_club, LIMIT - 1)
    rope = make_item(free_club, "Rope", value_cp=100)
    text = build([[rope.pk, "Rope", "", "4", "", ""]])
    resp = login(club_admin).post(
        url(free_club), {"confirm": "1", "signed": signed(free_club, text)}
    )
    assert resp.status_code == 302
    rope.refresh_from_db()
    assert rope.value_cp == 400


@pytest.mark.story("U731")
def test_armor_change_add_and_error(club):
    mail = make_item(club, "Mail", armor_base_ac=14, armor_dex="max2")
    header = ["id", "name", "armor_base_ac", "armor_dex", "ac_bonus"]
    plan = sheet_import.parse_upload(club, build([[mail.pk, "Mail", "16", "none", "+1"]], header))
    assert plan.ok
    assert {d[0] for d in plan.changes[0].diffs} == {"armor_base_ac", "armor_dex", "ac_bonus"}
    sheet_import.apply(club, plan)
    mail.refresh_from_db()
    assert (mail.armor_base_ac, mail.armor_dex, mail.ac_bonus) == (16, "none", 1)
    plan = sheet_import.parse_upload(club, build([["", "Shield", "", "full", ""]], header))
    assert not plan.ok
    assert [(e.row, e.column) for e in plan.errors] == [(2, "armor_dex")]
    plan = sheet_import.parse_upload(club, build([["", "Plate", "18", "none", ""]], header))
    assert plan.adds[0].armor_text == "AC 18"
    sheet_import.apply(club, plan)
    plate = Item.objects.get(club=club, name="Plate")
    assert (plate.armor_base_ac, plate.armor_dex) == (18, "none")
