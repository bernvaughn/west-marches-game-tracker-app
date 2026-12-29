from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from django.conf import settings
from django.urls import resolve, reverse

from downtime import services
from downtime.models import DowntimeEntry
from downtime.views.play import ReplayView
from downtime.wheel import COLOURS, _colour_indexes, wheel_payload

pytestmark = [pytest.mark.django_db, pytest.mark.story("D3")]


def url(name, club, *args):
    return reverse(f"downtime:{name}", args=[club.slug, *args])


@pytest.fixture
def result(character, action, entries):
    services.award(character, 3)
    return services.spend(character, action, None)


def test_payload_matches_weights(result, entries):
    p = wheel_payload(result)
    assert p["chosen"] == [e.pk for e in entries].index(result.entry_id)
    assert sum(s["angle"] for s in p["slices"]) == pytest.approx(360)
    assert p["slices"][-1]["end"] == 360.0
    for s, e in zip(p["slices"], entries, strict=True):
        assert s["angle"] == pytest.approx(e.weight / 4 * 360)
    for a, b in zip(p["slices"], p["slices"][1:], strict=False):
        assert a["end"] == pytest.approx(b["start"])
    chosen = p["slices"][p["chosen"]]
    assert chosen["start"] <= (-p["final_rotation"]) % 360 <= chosen["end"]


def test_single_entry_is_full_circle(character, action):
    DowntimeEntry.objects.create(action=action, label="Only", weight=2)
    services.award(character, 1)
    p = wheel_payload(services.spend(character, action, None))
    assert len(p["slices"]) == 1 and p["slices"][0]["angle"] == 360


def test_deleted_entry_gives_none_and_page_renders(login, club, player, result):
    result.entry.delete()
    result.refresh_from_db()
    assert wheel_payload(result) is None
    r = login(player).get(url("result", club, result.pk))
    assert r.status_code == 200 and b"data-downtime-wheel" not in r.content


def test_result_page_works_without_js(login, club, player, result):
    body = login(player).get(url("result", club, result.pk)).content.decode()
    assert result.entry.label in body
    assert "data-downtime-wheel" not in body and "downtime_wheel.js" not in body
    assert "hidden" not in body.split("data-wheel-result")[1].split(">")[0]


def test_htmx_spend_returns_modal(login, club, player, character, action, entries):
    services.award(character, 2)
    r = login(player).post(url("spend", club, action.pk), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    body = r.content.decode()
    assert "<html" not in body and "data-downtime-wheel" in body and "modal-header" in body


def test_htmx_spend_without_points_redirects(login, club, player, character, action, entries):
    r = login(player).post(url("spend", club, action.pk), HTTP_HX_REQUEST="true")
    assert r["HX-Redirect"] == url("play", club)


def test_plain_spend_still_redirects(login, club, player, character, action, entries):
    services.award(character, 1)
    r = login(player).post(url("spend", club, action.pk))
    assert r.status_code == 302


def test_result_modal_cross_club_404(login, club, other_club, player, result):
    from accounts.models import Membership, User

    u = User.objects.create_user("y@example.com", password="pw", display_name="Y")
    Membership.objects.create(user=u, club=other_club)
    r = login(u).get(url("result", other_club, result.pk), HTTP_HX_REQUEST="true")
    assert r.status_code == 404


def test_reduced_motion_guards():
    base = Path(settings.BASE_DIR)
    assert "prefers-reduced-motion" in (base / "static/js/downtime_wheel.js").read_text()
    assert "prefers-reduced-motion" in (base / "static/css/areas/downtime.css").read_text()


def test_modal_spin_waits_until_shown():
    """A transition on a display:none modal never runs; the browser check proves the spin."""
    js = (Path(settings.BASE_DIR) / "static/js/downtime_wheel.js").read_text()
    assert "shown.bs.modal" in js


def test_replay_url_resolves_to_view(club, result):
    match = resolve(url("replay", club, result.pk))
    assert match.func.view_class == ReplayView


def test_replay_renders_spin_modal(login, club, player, result):
    body = (
        login(player).get(url("replay", club, result.pk), HTTP_HX_REQUEST="true").content.decode()
    )
    assert "<html" not in body
    assert "data-downtime-wheel" in body
    assert result.entry.label in body
    assert "modal-header" in body


def test_replay_returns_full_page_without_js(login, club, player, result):
    body = login(player).get(url("replay", club, result.pk)).content.decode()
    assert "<html" in body
    assert result.entry.label in body


def test_replay_cross_club_404(login, club, other_club, player, result):
    from accounts.models import Membership, User

    u = User.objects.create_user("z@example.com", password="pw", display_name="Z")
    Membership.objects.create(user=u, club=other_club)
    r = login(u).get(url("replay", club, result.pk), HTTP_HX_REQUEST="true")
    assert r.status_code == 404


def _wheel_with_n(character, action, n):
    """Create n equal-weight entries on the action, spend, and return (result, payload)."""
    for i in range(n):
        DowntimeEntry.objects.create(action=action, label=f"Outcome {i + 1}", weight=1, order=i)
    services.award(character, 1)
    result = services.spend(character, action, None)
    return result, wheel_payload(result)


@pytest.mark.parametrize("n", [1, 2, 9, 10, 19, 20, 28])
def test_colour_index_and_colour_match(character, action, n):
    _, p = _wheel_with_n(character, action, n)
    assert [s["colour_index"] for s in p["slices"]] == _colour_indexes(n)
    for s in p["slices"]:
        assert s["colour"] == COLOURS[s["colour_index"]]


@pytest.mark.parametrize("n", [1, 2, 9, 10, 19, 20, 28])
def test_colour_indexes_stay_in_palette(character, action, n):
    _, p = _wheel_with_n(character, action, n)
    assert all(0 <= s["colour_index"] <= 8 for s in p["slices"])


@pytest.mark.parametrize("n", [1, 2, 9, 10, 19, 20, 28])
def test_adjacent_slices_differ(character, action, n):
    _, p = _wheel_with_n(character, action, n)
    colours = [s["colour"] for s in p["slices"]]
    for a, b in zip(colours, colours[1:], strict=False):
        assert a != b


@pytest.mark.parametrize("n", [10, 19])
def test_last_slice_differs_from_first_and_neighbour(character, action, n):
    _, p = _wheel_with_n(character, action, n)
    colours = [s["colour"] for s in p["slices"]]
    assert colours[-1] != colours[0]
    assert colours[-1] != colours[-2]


@pytest.mark.parametrize("n", [10, 19])
def test_result_modal_has_swatch_for_every_legend_item(login, club, player, character, action, n):
    for i in range(n):
        DowntimeEntry.objects.create(action=action, label=f"Outcome {i + 1}", weight=1, order=i)
    services.award(character, 1)
    r = login(player).post(url("spend", club, action.pk), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    body = r.content.decode()
    assert "data-downtime-wheel" in body
    soup = BeautifulSoup(body, "html.parser")
    swatches = soup.select(".wm-wheel-swatch")
    assert len(swatches) == n, f"expected {n} swatches, got {len(swatches)}"
    css = Path(settings.BASE_DIR).joinpath("static/css/areas/downtime.css").read_text()
    for sw in swatches:
        classes = [c for c in (sw.get("class") or []) if c.startswith("wm-wheel-swatch--")]
        assert classes, f"swatch missing colour class: {sw}"
        assert len(classes) == 1
        idx = int(classes[0].split("--", 1)[1])
        assert 0 <= idx <= 8
        assert f".wm-wheel-swatch--{idx} {{" in css, f"no CSS rule for {classes[0]}"


def _labels_for(login, club, player, character, action, specs):
    for i, (label, weight, shown) in enumerate(specs):
        DowntimeEntry.objects.create(
            action=action, label=label, weight=weight, order=i, shown=shown
        )
    services.award(character, 1)
    url = reverse("downtime:spend", args=[club.slug, action.pk])
    r = login(player).post(url, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    soup = BeautifulSoup(r.content.decode(), "html.parser")
    legend = soup.select(".wm-wheel-legend li")
    return soup.select(".wm-wheel-label"), legend


@pytest.mark.story("D3")
def test_short_label_on_wide_slices_is_drawn(login, club, player, character, action):
    labels, legend = _labels_for(
        login, club, player, character, action, [("Wolf pelts", 1, True), ("Nothing", 1, True)]
    )
    assert [t.text for t in labels] == ["Wolf pelts", "Nothing"]
    assert all(t["font-size"] == "10" for t in labels)
    assert len(legend) == 2


@pytest.mark.story("D3")
def test_thin_slice_with_long_label_is_left_out(login, club, player, character, action):
    specs = [
        ("Wolf pelts", 49, True),
        ("A rare silver locket of the north", 2, True),
        ("Bread", 49, True),
    ]
    labels, legend = _labels_for(login, club, player, character, action, specs)
    assert "A rare silver loc…" not in [t.text for t in labels]
    assert len(labels) == 2
    assert len(legend) == 3


@pytest.mark.story("D3")
def test_fifty_slice_wheel_draws_no_labels(login, club, player, character, action):
    specs = [(f"Outcome {i}", 1, True) for i in range(50)]
    labels, legend = _labels_for(login, club, player, character, action, specs)
    assert labels == []
    assert len(legend) == 50


@pytest.mark.story("D3")
def test_secret_thin_slice_still_draws_question_mark(login, club, player, character, action):
    specs = [("Wolf pelts", 98, True), ("Hidden", 2, False)]
    labels, legend = _labels_for(login, club, player, character, action, specs)
    assert "?" in [t.text for t in labels]
    assert len(legend) == 2


def test_rendered_wheel_has_font_size_on_labels(login, club, player, character, action):
    """The rendered wheel SVG has font-size attribute on each label."""
    for i in range(12):
        DowntimeEntry.objects.create(action=action, label=f"Outcome {i + 1}", weight=1, order=i)
    services.award(character, 1)
    url = reverse("downtime:spend", args=[club.slug, action.pk])
    r = login(player).post(url, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    body = r.content.decode()
    soup = BeautifulSoup(body, "html.parser")
    labels = soup.select(".wm-wheel-label")
    assert len(labels) == 12
    for label in labels:
        assert label.has_attr("font-size")
        assert label["font-size"] == "10"


def test_base_html_includes_downtime_css(rf):
    """base.html links the downtime.css area stylesheet."""
    from django.template.loader import render_to_string

    request = rf.get("/")
    html = render_to_string("base.html", {}, request=request)
    assert "css/areas/downtime.css" in html


class _FirstRng:
    def random(self):
        return 0.0


def _first_entry_result(character, action, weights):
    for i, w in enumerate(weights):
        DowntimeEntry.objects.create(
            action=action, label=f"A long winning label number {i}", weight=w, order=i
        )
    services.award(character, 3)
    return services.spend(character, action, None, _FirstRng())


@pytest.mark.story("U975")
@pytest.mark.parametrize(("weights", "rare"), [((1, 9), True), ((10, 89), False)])
def test_rare_win_flag_edge(character, action, weights, rare):
    # 1 of 10 is exactly 10.0 percent; 10 of 99 is 10.1 percent.
    p = wheel_payload(_first_entry_result(character, action, weights))
    assert p["rare_win"] is rare


@pytest.mark.story("U975")
@pytest.mark.parametrize(("weights", "rare"), [((1, 9), True), ((1, 1), False)])
def test_spin_modal_win_label_skip_and_rare_flag(
    login, club, player, character, action, weights, rare
):
    result = _first_entry_result(character, action, weights)
    body = (
        login(player).get(url("replay", club, result.pk), HTTP_HX_REQUEST="true").content.decode()
    )
    soup = BeautifulSoup(body, "html.parser")
    fig = soup.select_one("[data-downtime-wheel]")
    assert fig.has_attr("data-wm-rare-win") is rare
    win = soup.select_one("[data-wheel-win][role=status]")
    assert win.get_text(strip=True) == result.entry.label
    assert len(result.entry.label) > 18
    assert soup.select_one("[data-wheel-skip]") is not None
    assert soup.select_one("text[data-chosen-label]") is not None


@pytest.mark.story("U975")
def test_spin_modal_footer_has_hidden_next_job(login, club, player, character, action, entries):
    services.award(character, 3)
    result = services.spend(character, action, None)
    body = (
        login(player).get(url("replay", club, result.pk), HTTP_HX_REQUEST="true").content.decode()
    )
    link = BeautifulSoup(body, "html.parser").select_one(".modal-footer [data-wheel-next-job]")
    assert link is not None and link.has_attr("hidden")
    assert "Start another action" in link.get_text()


@pytest.mark.story("U975")
def test_spin_modal_footer_has_no_next_job_without_points(
    login, club, player, character, action, entries
):
    services.award(character, 1)
    result = services.spend(character, action, None)
    body = (
        login(player).get(url("replay", club, result.pk), HTTP_HX_REQUEST="true").content.decode()
    )
    assert "data-wheel-next-job" not in body


@pytest.mark.story("U975")
def test_script_reads_only_the_rare_flag():
    js = (Path(settings.BASE_DIR) / "static/js/downtime_wheel.js").read_text()
    assert "data-wm-rare-win" in js
    assert "data-wheel-skip" in js
    assert "percent" not in js


@pytest.mark.story("U975")
def test_secret_win_line_holds_no_real_label(login, club, player, character, action):
    DowntimeEntry.objects.create(
        action=action, label="Secret pelt of the long winter", weight=1, order=0, shown=False
    )
    DowntimeEntry.objects.create(action=action, label="Bread", weight=1, order=1)
    services.award(character, 3)
    result = services.spend(character, action, None, _FirstRng())
    body = (
        login(player).get(url("replay", club, result.pk), HTTP_HX_REQUEST="true").content.decode()
    )
    assert "Secret pelt" not in body
