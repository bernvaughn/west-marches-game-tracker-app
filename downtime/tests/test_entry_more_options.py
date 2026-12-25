import re

import pytest
from django.urls import reverse

from downtime.models import DowntimeEntry
from downtime.tests.test_action_form_layout import base_data, get_page, live_part

pytestmark = pytest.mark.django_db


def edit_url(club, action):
    return reverse("downtime:action_edit", args=[club.slug, action.pk])


def more_block(row_html):
    m = re.search(r"<details class=\"wm-entry-more\"[^>]*>.*?</details>", row_html, flags=re.S)
    return m.group(0)


def first_row(body):
    return live_part(body).split("data-entry-row")[1]


@pytest.mark.story("U1415")
def test_gp_is_outside_more_options(login, club, club_admin, action, entries):
    row = first_row(get_page(login, club, club_admin, action))
    more = more_block(row)
    outside = row.replace(more, "")
    assert "entries-0-coins_gp" in outside
    for name in ("weight", "order", "coins_pp", "coins_sp", "coins_cp"):
        assert f"entries-0-{name}" in more
        assert f"entries-0-{name}" not in outside


@pytest.mark.story("U1415")
def test_template_row_more_options_closed(login, club, club_admin, action, entries):
    body = get_page(login, club, club_admin, action)
    tpl = re.search(r"<template data-entry-template.*?</template>", body, flags=re.S).group(0)
    tag = re.search(r"<details class=\"wm-entry-more\"[^>]*>", tpl).group(0)
    assert " open" not in tag


@pytest.mark.story("U1416")
@pytest.mark.parametrize(
    ("weight", "order", "coins", "is_open"),
    [(3, 0, 500, True), (1, 2, 500, True), (1, 0, 1234, True), (1, 0, 500, False)],
)
def test_more_options_open_state(
    login, club, club_admin, action, entries, weight, order, coins, is_open
):
    e = entries[0]
    DowntimeEntry.objects.filter(pk=e.pk).update(weight=weight, order=order, coins=coins)
    row = first_row(get_page(login, club, club_admin, action))
    tag = re.search(r"<details class=\"wm-entry-more\"[^>]*>", row).group(0)
    assert (" open" in tag) is is_open


@pytest.mark.story("U1416")
def test_error_opens_more_options(login, club, club_admin, action, entries):
    data = base_data(entries[:2], **{"entries-0-order": "x"})
    row = first_row(login(club_admin).post(edit_url(club, action), data).content.decode())
    tag = re.search(r"<details class=\"wm-entry-more\"[^>]*>", row).group(0)
    assert " open" in tag


@pytest.mark.story("U1416")
def test_edit_keeps_values_and_gp_saves(login, club, club_admin, action, entries):
    e = entries[0]
    DowntimeEntry.objects.filter(pk=e.pk).update(weight=3, order=2, coins=1234)
    e.refresh_from_db()
    page = get_page(login, club, club_admin, action)
    data = base_data(entries[:2], **{"entries-0-label": "New label"})
    for unit, n in zip(("pp", "gp", "sp", "cp"), (0, 12, 3, 4), strict=True):
        data[f"entries-0-coins_{unit}"] = str(n)
    assert page
    login(club_admin).post(edit_url(club, action), data)
    e.refresh_from_db()
    assert (e.label, e.weight, e.order, e.coins) == ("New label", 3, 2, 1234)
    data.update(
        {
            "entries-0-coins_pp": "",
            "entries-0-coins_gp": "7",
            "entries-0-coins_sp": "",
            "entries-0-coins_cp": "",
        }
    )
    login(club_admin).post(edit_url(club, action), data)
    e.refresh_from_db()
    assert e.coins == 700
