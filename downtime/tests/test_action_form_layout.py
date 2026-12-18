import re
from html.parser import HTMLParser

import pytest
from django.urls import reverse

from downtime.models import DowntimeEntry, DowntimeEntryItem

pytestmark = [pytest.mark.django_db, pytest.mark.story("U649")]


def edit_url(club, action):
    return reverse("downtime:action_edit", args=[club.slug, action.pk])


def get_page(login, club, club_admin, action):
    return login(club_admin).get(edit_url(club, action)).content.decode()


def live_part(body):
    """The page without the <template> blocks."""
    return re.sub(r"<template.*?</template>", "", body, flags=re.S)


def base_data(entries, **over):
    data = {
        "name": "Bakery",
        "description": "",
        "cost": "1",
        "start_date": "",
        "end_date": "",
        "entries-TOTAL_FORMS": "2",
        "entries-INITIAL_FORMS": "2",
        "entries-MIN_NUM_FORMS": "0",
        "entries-MAX_NUM_FORMS": "1000",
    }
    for i, e in enumerate(entries):
        data.update(
            {
                f"entries-{i}-id": str(e.pk),
                f"entries-{i}-label": e.label,
                f"entries-{i}-weight": str(e.weight),
                f"entries-{i}-order": str(e.order),
                f"entries-{i}-coins": "",
                f"entries-{i}-items-TOTAL_FORMS": "0",
                f"entries-{i}-items-INITIAL_FORMS": "0",
                f"entries-{i}-items-MIN_NUM_FORMS": "0",
                f"entries-{i}-items-MAX_NUM_FORMS": "1000",
            }
        )
    data.update(over)
    return data


def test_edit_page_has_no_blank_entry_forms(login, club, club_admin, action, entries):
    body = get_page(login, club, club_admin, action)
    live = live_part(body)
    assert live.count("data-entry-row") == len(entries)
    assert 'name="entries-TOTAL_FORMS" value="2"' in live
    assert "entries-2-label" not in live
    assert '<details name="entries"' in live
    assert "wm-save-bar" in live
    assert "data-add-entry" in live


def test_entry_template_nests_item_prefix(login, club, club_admin, action, entries):
    body = get_page(login, club, club_admin, action)
    template = re.search(r"<template data-entry-template>(.*?)</template>", body, re.S)
    assert template
    assert "entries-__prefix__-label" in template.group(1)
    assert "entries-__prefix__-items-__prefix__" in template.group(1)
    assert "entries-__prefix__-items-TOTAL_FORMS" in template.group(1)


def test_post_adds_entry_and_item(login, club, club_admin, action, entries, item):
    data = base_data(
        entries,
        **{
            "entries-TOTAL_FORMS": "3",
            "entries-2-label": "Pie",
            "entries-2-weight": "2",
            "entries-2-order": "2",
            "entries-2-coins": "",
            "entries-2-items-TOTAL_FORMS": "1",
            "entries-2-items-INITIAL_FORMS": "0",
            "entries-2-items-MIN_NUM_FORMS": "0",
            "entries-2-items-MAX_NUM_FORMS": "1000",
            "entries-2-items-0-item": str(item.pk),
            "entries-2-items-0-quantity": "2",
        },
    )
    r = login(club_admin).post(edit_url(club, action), data)
    assert r.status_code == 302, r.content.decode()[:2000]
    pie = DowntimeEntry.objects.get(action=action, label="Pie")
    assert DowntimeEntryItem.objects.filter(entry=pie, item=item, quantity=2).exists()


def test_post_delete_removes_entry(login, club, club_admin, action, entries):
    data = base_data(entries, **{"entries-1-DELETE": "on"})
    r = login(club_admin).post(edit_url(club, action), data)
    assert r.status_code == 302
    assert not DowntimeEntry.objects.filter(pk=entries[1].pk).exists()
    assert DowntimeEntry.objects.filter(pk=entries[0].pk).exists()


class _Labels(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_label = False
        self.texts = []

    def handle_starttag(self, tag, attrs):
        if tag == "label":
            self.in_label = True
            self.texts.append("")

    def handle_endtag(self, tag):
        if tag == "label":
            self.in_label = False

    def handle_data(self, data):
        if self.in_label:
            self.texts[-1] += data


def test_no_label_ends_in_colon(login, club, club_admin, action, entries):
    parser = _Labels()
    parser.feed(get_page(login, club, club_admin, action))
    labels = [t.replace("*", "").strip() for t in parser.texts]
    assert labels
    assert not [t for t in labels if t.endswith(":")]
