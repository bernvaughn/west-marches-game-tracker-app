import pytest
from django.urls import reverse

from character_build.tests.test_numbers import grant, hero  # noqa: F401
from character_options.models import FeatureOption
from play_tracker.tests import factories
from play_tracker.tests.test_play_tabs_browser import CLIPPED, _open, _session_id
from play_tracker.tests.test_state_switch import _ac, _ac_cell

pytestmark = [pytest.mark.django_db, pytest.mark.story("U858")]
JSON = {"HTTP_ACCEPT": "application/json"}


@pytest.fixture
def timed_copy(club, hero):  # noqa: F811
    versatility = grant(
        club,
        hero,
        [],
        name="Skill Versatility",
        choice_kind="skill_tool",
        choice_from=["stealth", "thieves_tools"],
        choice_count=1,
        choice_timing="long_rest",
    )
    fey = grant(
        club,
        hero,
        [],
        name="Fey Gift",
        choice_kind="option",
        choice_count=1,
        choice_timing="use",
        uses_kind="fixed",
        uses_count=2,
        recharge="long",
    )
    FeatureOption.objects.create(feature=fey, name="Hospitality", effects=[_ac(2)])
    FeatureOption.objects.create(feature=fey, name="Passage", effects=[_ac(1)])
    return factories.make_play_copy(hero), f"feature-{versatility.pk}", f"feature-{fey.pk}"


def test_rest_pick_applies_skill_or_tool_and_resets(club, player, login, timed_copy):
    copy, feature, _ = timed_copy
    client = login(player)
    args = [club.slug, copy.pk]
    page = reverse("play_tracker:play_copy", args=args)
    act = reverse("play_tracker:act", args=args)
    rest = reverse("play_tracker:rest", args=args)
    prompt = f'id="pc-pick-option-{feature}"'
    assert prompt in client.get(page).content.decode()
    assert (
        client.post(act, {"op": "pick", "feature": feature, "pick": "stealth"}).status_code == 302
    )
    html = client.get(page).content.decode()
    assert prompt not in html
    assert "Chosen until your next long rest: Stealth" in html
    assert "<span>Stealth</span> <strong>+4</strong>" in html

    tool_pick = {"op": "pick", "feature": feature, "pick": "thieves_tools"}
    assert client.post(act, tool_pick, **JSON).status_code == 400
    client.post(rest, {"rest": "short"})
    assert prompt not in client.get(page).content.decode()
    client.post(rest, {"rest": "long"})
    assert prompt in client.get(page).content.decode()
    assert client.post(act, tool_pick).status_code == 302
    assert "Thieves&#x27; Tools (Skill Versatility)" in client.get(page).content.decode()

    new_copy = factories.make_play_copy(copy.character)
    new_page = reverse("play_tracker:play_copy", args=[club.slug, new_copy.pk])
    assert prompt in client.get(new_page).content.decode()


def test_each_spend_needs_a_pick_and_undo_restores_the_previous_pick(
    club, player, login, timed_copy
):
    copy, _, box = timed_copy
    client = login(player)
    args = [club.slug, copy.pk]
    page = reverse("play_tracker:play_copy", args=args)
    act = reverse("play_tracker:act", args=args)
    html = client.get(page).content.decode()
    assert f'id="pc-box-pick-{box}"' in html
    base = int(_ac_cell(html))
    spend = {"op": "spend", "box": box}
    assert client.post(act, spend, **JSON).status_code == 400
    assert client.post(act, spend | {"pick": "unknown"}, **JSON).status_code == 400
    options = next(p["options"] for p in copy.snapshot["picks"] if p["feature"] == box)
    keys = {option["label"]: option["key"] for option in options}
    for label, bonus in (("Hospitality", 2), ("Passage", 1)):
        assert client.post(act, spend | {"pick": keys[label]}).status_code == 302
        html = client.get(page).content.decode()
        assert f"Chosen: {label} (AC +{bonus})" in html
        assert int(_ac_cell(html)) == base + bonus
    assert client.post(act, spend | {"pick": keys["Hospitality"]}, **JSON).status_code == 400
    client.post(reverse("play_tracker:undo", args=args))
    copy.refresh_from_db()
    assert copy.state["spent"] == {box: 1}
    assert copy.state["picked"] == {box: keys["Hospitality"]}
    assert int(_ac_cell(client.get(page).content.decode())) == base + 2
    assert client.post(act, {"op": "restore", "box": box}).status_code == 302
    client.post(reverse("play_tracker:rest", args=args), {"rest": "long"})
    copy.refresh_from_db()
    assert copy.state["picked"] == {}
    assert int(_ac_cell(client.get(page).content.decode())) == base


@pytest.mark.browser
@pytest.mark.parametrize("width", [390, 1280])
def test_timed_choices_fit_and_refresh(live_server, club, player, timed_copy, width):
    from playwright.sync_api import sync_playwright

    copy, feature, box = timed_copy
    session_id = _session_id(player)
    with sync_playwright() as pw:
        browser, page = _open(pw, live_server, club, session_id, copy, width)
        try:
            choices = page.locator(f"#pc-pick-{feature}")
            fey = page.locator(f"#pc-box-{box}")
            assert choices.locator("select").is_visible()
            assert fey.locator("select").is_visible()
            selectors = "#pc-picks, #pc-picks select, #" + f"pc-box-{box}, #pc-box-{box} select"
            assert page.eval_on_selector_all(selectors, CLIPPED) == []

            choices.locator("select").select_option("stealth")
            choices.get_by_role("button", name="Choose").click()
            assert "Chosen until your next long rest: Stealth" in choices.inner_text()
            fey.locator("select").select_option(label="Hospitality")
            fey.get_by_role("button", name="ready").first.click()
            assert "Chosen: Hospitality" in fey.inner_text()
            assert page.eval_on_selector_all(selectors, CLIPPED) == []
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

            page.get_by_role("button", name="Undo", exact=True).click()
            assert "Chosen: Hospitality" not in fey.inner_text()
        finally:
            browser.close()
