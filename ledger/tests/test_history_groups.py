import datetime

import pytest
from bs4 import BeautifulSoup
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from downtime.models import DowntimeAction, DowntimeEntry, DowntimeResult
from ledger.services import Line, record
from play_sessions.models import PlaySession, SessionWrapup
from tests.html_utils import visible_text

pytestmark = pytest.mark.django_db


def hist(club, character, **params):
    url = reverse("ledger:character_history", args=[club.slug, character.pk])
    if params:
        url += "?" + "&".join(f"{k}={v}" for k, v in params.items())
    return url


def make_action(club, name="Odd Jobs Around Town"):
    return DowntimeAction.objects.create(club=club, name=name)


def make_result(club, character, action, coins=14, day=1, item=None):
    entry = DowntimeEntry.objects.create(action=action, label="Work", weight=1, coins=coins)
    lines = [Line(coins=coins * 100)]
    if item is not None:
        lines.append(Line(item=item, quantity=1))
    ledger_entry = record(character, "award", lines, note="x", date=datetime.date(2025, 1, day))
    return DowntimeResult.objects.create(
        character=character, action=action, entry=entry, ledger_entry=ledger_entry
    )


def make_path_result(character, action):
    return DowntimeResult.objects.create(
        character=character,
        action=action,
        path=[{"prompt_text": "Door?", "choice_label": "Open"}],
    )


@pytest.mark.story("U1315")
def test_run_of_one_action_is_one_row(login, player, club, character):
    action = make_action(club)
    for day in range(1, 7):
        make_result(club, character, action, coins=14, day=day)
    html = login(player).get(hist(club, character)).content.decode()
    text = visible_text(html)
    assert "Odd Jobs Around Town x6" in text
    assert len(BeautifulSoup(html, "html.parser").select("td.wm-col-optional details")) == 1
    assert "84 gp" in text


@pytest.mark.story("U1315")
def test_other_action_or_entry_splits_the_run(login, player, club, character):
    a, b = make_action(club), make_action(club, "Other Job")
    make_result(club, character, a, day=1)
    make_result(club, character, a, day=2)
    make_result(club, character, b, day=3)
    make_result(club, character, a, day=4)
    make_result(club, character, a, day=5)
    make_result(club, character, a, day=7)
    record(character, "award", [Line(coins=100)], note="between", date=datetime.date(2025, 1, 6))
    make_result(club, character, a, day=8)
    html = login(player).get(hist(club, character)).content.decode()
    # [8,7] group, "between", [5,4] group, b alone, [2,1] group
    groups = BeautifulSoup(html, "html.parser").select("td.wm-col-optional details")
    assert len(groups) == 3
    assert all("Odd Jobs Around Town x2" in group.summary.text for group in groups)


@pytest.mark.story("U1315")
def test_single_result_stays_plain(login, player, club, character):
    make_result(club, character, make_action(club))
    html = login(player).get(hist(club, character)).content.decode()
    assert "<details" not in html
    assert " x1" not in visible_text(html)


@pytest.mark.story("U1316")
def test_group_opens_to_each_result(login, player, club, character):
    action = make_action(club)
    results = [make_result(club, character, action, day=d) for d in (1, 2, 3)]
    html = login(player).get(hist(club, character)).content.decode()
    assert "<details" in html
    for r in results:
        assert f"#{r.ledger_entry_id}" in html


@pytest.fixture
def mixed(club, character, item):
    action = make_action(club)
    record(character, "award", [Line(coins=500)], note="plain coins")
    record(character, "purchase", [Line(item=item, quantity=1)], note="bought rope")
    make_result(club, character, action, day=2)
    when = timezone.now()
    session = PlaySession.objects.create(club=club, title="S", starts_at=when)
    wrapped = record(character, "award", [Line(coins=700)], note="wrap-up pay")
    wrapup = SessionWrapup.objects.create(session=session, created_by=character.owner.user)
    wrapup.ledger_entries.add(wrapped)
    return action


@pytest.mark.story("U1317")
@pytest.mark.parametrize(
    ("kind", "shown", "hidden"),
    [
        ("all", ["plain coins", "bought rope", "Downtime: Odd Jobs", "wrap-up pay"], []),
        ("coins", ["plain coins", "Downtime: Odd Jobs", "wrap-up pay"], ["bought rope"]),
        ("items", ["bought rope"], ["plain coins", "wrap-up pay"]),
        ("downtime", ["Downtime: Odd Jobs"], ["plain coins", "bought rope", "wrap-up pay"]),
        ("sessions", ["wrap-up pay"], ["plain coins", "bought rope", "Downtime: Odd Jobs"]),
        ("nonsense", ["plain coins", "bought rope", "wrap-up pay"], []),
    ],
)
def test_filter(login, player, club, character, mixed, kind, shown, hidden):
    resp = login(player).get(hist(club, character, kind=kind))
    assert resp.status_code == 200
    text = visible_text(resp.content.decode())
    for s in shown:
        assert s in text
    for s in hidden:
        assert s not in text


@pytest.mark.story("U1317")
def test_empty_filter_says_so(login, player, club, character):
    text = visible_text(login(player).get(hist(club, character, kind="items")).content.decode())
    assert "No rows of this kind." in text


@pytest.mark.story("U1318")
def test_pager_keeps_filter_and_filter_links_reset_page(login, player, club, character):
    for _ in range(55):
        record(character, "award", [Line(coins=100)])
    html = login(player).get(hist(club, character, kind="coins")).content.decode()
    nxt = [part for part in html.split('href="') if part.split('"')[0].count("page=2")]
    assert nxt and "kind=coins" in nxt[0].split('"')[0]
    nav = html.split('aria-label="Show"')[1].split("</nav>")[0]
    assert "page=" not in nav
    assert "kind=coins" in nav


@pytest.mark.story("U1319")
def test_query_count_is_fixed(login, player, club, character, item):
    action = make_action(club)

    def count(n):
        for i in range(n):
            make_result(club, character, action, day=1 + i % 20, item=item)
            make_path_result(character, action)
        c = login(player)
        with CaptureQueriesContext(connection) as ctx:
            assert c.get(hist(club, character)).status_code == 200
        return len(ctx)

    few = count(3)
    many = count(9)
    assert many <= few


@pytest.mark.story("U1319")
def test_pathed_result_beside_ledger_entry(login, player, club, character):
    record(character, "award", [Line(coins=100)], note="entry")
    make_path_result(character, make_action(club))
    assert login(player).get(hist(club, character)).status_code == 200
