"""The play copy in tabs, with the stored reference strip on top."""

import re

import pytest
from django.urls import reverse

from accounts.models import Membership
from play_tracker.models import PlayCopy
from play_tracker.tests import factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U844")]


@pytest.fixture
def copy(club, player):
    wiz = factories.wizard(club, Membership.objects.get(user=player, club=club))
    return factories.make_play_copy(wiz)


def _url(club, copy):
    return reverse("play_tracker:play_copy", args=[club.slug, copy.pk])


def _get(login, player, club, copy, query=""):
    return login(player).get(_url(club, copy) + query)


def _hidden(html, key):
    tag = re.search(rf'<div[^>]*id="pc-tab-{key}-panel"[^>]*>', html)
    assert tag, key
    return " hidden" in tag.group(0)


def test_strip_shows_reference_values(login, player, club, copy):
    snap = copy.snapshot
    snap["reference"].update(ac=15, initiative="+4", passive_perception=14, speed="30 ft.")
    PlayCopy.objects.filter(pk=copy.pk).update(snapshot=snap)
    ref = snap["reference"]
    html = _get(login, player, club, copy).content.decode()
    strip = html[html.index('aria-label="Quick reference"') : html.index('role="tablist"')]
    assert f"<dd>{ref['ac']}</dd>" in strip
    assert f"<dd>{ref['initiative']}</dd>" in strip
    assert f"<dd>{ref['passive_perception']}</dd>" in strip
    assert "<dd>30 ft.</dd>" in strip
    for a in ref["abilities"]:
        assert a["modifier"] in strip


def test_empty_speed_shows_a_dash(login, player, club, copy):
    html = _get(login, player, club, copy).content.decode()
    assert re.search(r"Speed\s*(?:<span.*?</span></span>)?\s*</dt><dd>—</dd>", html, re.S)


def test_six_tabs_and_track_opens_first(login, player, club, copy):
    html = _get(login, player, club, copy).content.decode()
    labels = re.findall(r'role="tab"[^>]*>\s*([A-Za-z]+)', html)
    assert labels == ["Track", "Stats", "Spells", "Features", "Items", "Notes"]
    assert not _hidden(html, "track")
    for key in ("stats", "spells", "features", "items", "notes"):
        assert _hidden(html, key)


def test_tab_param_opens_that_tab(login, player, club, copy):
    html = _get(login, player, club, copy, "?tab=stats").content.decode()
    assert not _hidden(html, "stats") and _hidden(html, "track")
    assert "Saving throws" in html and "Skills" in html


def test_unknown_tab_falls_back_to_track(login, player, club, copy):
    html = _get(login, player, club, copy, "?tab=nope").content.decode()
    assert not _hidden(html, "track")


def test_spells_tab_holds_the_slots(login, player, club, copy):
    html = _get(login, player, club, copy, "?tab=spells").content.decode()
    assert not _hidden(html, "spells")
    track = html[html.index('id="pc-tab-track-panel"') : html.index('id="pc-tab-stats-panel"')]
    spells = html[html.index('id="pc-tab-spells-panel"') : html.index('id="pc-tab-features-panel"')]
    assert "pc-group-spell_slots" not in track
    assert "pc-group-spell_slots" in spells


def test_no_spells_tab_without_slots_or_spells(login, player, club, copy):
    snap = copy.snapshot
    snap["boxes"] = [b for b in snap["boxes"] if b["group"] not in ("spell_slots", "pact")]
    snap["spells"] = []
    PlayCopy.objects.filter(pk=copy.pk).update(snapshot=snap)
    html = _get(login, player, club, copy, "?tab=spells").content.decode()
    assert 'id="pc-tab-spells"' not in html
    assert not _hidden(html, "track")


def test_tools_show_and_old_copy_renders(login, player, club, copy):
    snap = copy.snapshot
    snap["reference"]["tools"] = [{"label": "Thieves' tools"}]
    PlayCopy.objects.filter(pk=copy.pk).update(snapshot=snap)
    assert "Thieves&#x27; tools" in _get(login, player, club, copy, "?tab=stats").content.decode()
    del snap["reference"]["tools"]
    PlayCopy.objects.filter(pk=copy.pk).update(snapshot=snap)
    response = _get(login, player, club, copy, "?tab=stats")
    assert response.status_code == 200
    assert "Tool proficiencies" not in response.content.decode()


def test_slot_spend_without_js_returns_to_spells_tab(login, player, club, copy):
    box = next(b for b in copy.snapshot["boxes"] if b["group"] == "spell_slots")
    response = login(player).post(
        reverse("play_tracker:act", args=[club.slug, copy.pk]), {"box": box["key"], "op": "spend"}
    )
    assert response.status_code == 302
    assert response["Location"].endswith(f"{_url(club, copy)}?tab=spells#pc-box-{box['key']}")


def test_hp_change_without_js_stays_on_track(login, player, club, copy):
    response = login(player).post(
        reverse("play_tracker:act", args=[club.slug, copy.pk]), {"op": "damage", "amount": "1"}
    )
    assert response["Location"].endswith(f"{_url(club, copy)}#pc-hp")


def test_notes_save_without_js_returns_to_notes_tab(login, player, club, copy):
    response = login(player).post(
        reverse("play_tracker:notes", args=[club.slug, copy.pk]), {"notes": "Hi"}
    )
    assert response.status_code == 303
    assert response["Location"].endswith(f"{_url(club, copy)}?tab=notes#pc-notes")


@pytest.mark.story("PRSTORY")
def test_reference_has_a_fold_button_with_a_summary(login, player, club, copy):
    snap = copy.snapshot
    snap["reference"].update(ac=15, initiative="+4", speed="30 ft.")
    PlayCopy.objects.filter(pk=copy.pk).update(snapshot=snap)
    html = _get(login, player, club, copy).content.decode()
    button = re.search(r"<button[^>]*data-pc-ref-toggle[^>]*>(.*?)</button>", html, re.S)
    assert button
    assert 'aria-expanded="false"' in button.group(0)
    assert 'aria-controls="pc-ref-body"' in button.group(0)
    assert "AC 15 · Init +4 · Speed 30 ft." in re.sub(r"<[^>]+>|\s+", " ", button.group(0))
    assert 'id="pc-ref-body"' in html
    assert "<dd>15</dd>" in html
