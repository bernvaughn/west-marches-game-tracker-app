"""Show dice pools on the play copy and spend them in one undoable change."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from character_options.models import OptionFeature
from play_tracker import actions
from play_tracker.models import PlayCopyChange
from play_tracker.tests import factories
from play_tracker.tracker import Tracker

pytestmark = [pytest.mark.django_db, pytest.mark.story("U798")]
JSON = {"HTTP_ACCEPT": "application/json"}


@pytest.fixture
def pools(club, player, login):
    hero = factories.wizard(club, Membership.objects.get(user=player, club=club), level=20)

    def pool(name, columns, rows, recharge):
        feature = OptionFeature.objects.create(
            club=club,
            character_class=hero.class_option,
            name=name,
            level=3,
            edition=hero.rules_edition,
            uses_kind="table",
            recharge=recharge,
            level_table={
                "columns": columns,
                "rows": [{"level": level, "values": values} for level, values in rows],
            },
        )
        return f"feature-{feature.pk}"

    energy = pool(
        "Psionic Energy",
        ["Energy Dice", "Die"],
        [(3, ["4", "d6"]), (5, ["6", "d8"])],
        "short",
    )
    healing = pool("Healing Light", ["Healing Dice", "Die"], [(20, ["21", "d6"])], "long")
    points = pool("Points", ["Points"], [(3, ["5"])], "long")
    copy = factories.make_play_copy(hero)
    return copy, login(player), energy, healing, points


def _url(copy, view):
    return reverse(f"play_tracker:{view}", args=[copy.character.club.slug, copy.pk])


def test_page_shows_dice_size_and_all_21_circles(pools):
    copy, client, energy, healing, points = pools
    boxes = {box.key: box for box in Tracker.from_snapshot(copy.snapshot).boxes}
    assert boxes[energy].die == "d8"
    assert boxes[points].die == ""
    assert boxes[points].detail == "5 uses, long rest"
    response = client.get(_url(copy, "play_copy"))
    assert response.status_code == 200
    html = response.content.decode()
    assert "Energy Dice: 6 · Die: d8, short rest" in html
    assert "Healing Dice: 21 · Die: d6, long rest" in html
    assert f'id="pc-dice-{energy}"' in html
    assert f'id="pc-dice-{healing}"' in html
    assert f'id="pc-dice-{points}"' not in html
    assert (
        html.split(f'id="pc-box-{healing}"', 1)[1]
        .split("</form>", 1)[0]
        .count('class="wm-pc-circle"')
        == 21
    )


def test_spend_many_clamps_without_changing_input():
    state = {"spent": {"pool": 5}}
    assert actions.spend_many(state, "pool", 6, 4)["spent"] == {"pool": 6}
    assert state["spent"] == {"pool": 5}


def test_spend_dice_writes_one_change_and_undo_restores_it(pools):
    copy, client, energy, _, _ = pools
    response = client.post(
        _url(copy, "act"), {"op": "spend_dice", "box": energy, "amount": 4}, **JSON
    )
    assert response.status_code == 200
    assert response.json()["left"][energy] == 2
    change = PlayCopyChange.objects.get(play_copy=copy)
    assert change.kind == PlayCopyChange.Kind.SPEND
    assert change.after["spent"][energy] == 4
    assert change.summary == "Spend 4 dice from Psionic Energy"
    response = client.post(_url(copy, "undo"), **JSON)
    assert response.status_code == 200
    assert response.json()["left"][energy] == 6


def test_spend_dice_uses_actual_amount_and_skips_empty_pool(pools):
    copy, client, energy, _, _ = pools
    url = _url(copy, "act")
    data = {"op": "spend_dice", "box": energy, "amount": 4}
    assert client.post(url, data, **JSON).status_code == 200
    response = client.post(url, data, **JSON)
    assert response.status_code == 200
    assert response.json()["left"][energy] == 0
    assert (
        PlayCopyChange.objects.get(play_copy=copy, after__spent={energy: 6}).summary
        == "Spend 2 dice from Psionic Energy"
    )
    response = client.post(url, data, **JSON)
    assert response.json()["announce"].startswith("No change:")
    assert PlayCopyChange.objects.filter(play_copy=copy).count() == 2


def test_blank_amount_spends_one_die(pools):
    copy, client, energy, _, _ = pools
    response = client.post(_url(copy, "act"), {"op": "spend_dice", "box": energy}, **JSON)
    assert response.status_code == 200
    assert response.json()["left"][energy] == 5
    assert PlayCopyChange.objects.get(play_copy=copy).summary == "Spend 1 die from Psionic Energy"


@pytest.mark.parametrize("amount", ["0", "-1", "abc", "1.5"])
def test_invalid_amount_writes_nothing(pools, amount):
    copy, client, energy, _, _ = pools
    data = {"op": "spend_dice", "box": energy, "amount": amount}
    assert client.post(_url(copy, "act"), data, **JSON).status_code == 400
    assert not PlayCopyChange.objects.filter(play_copy=copy).exists()


def test_non_dice_box_refuses_bulk_spend(pools):
    copy, client, _, _, points = pools
    data = {"op": "spend_dice", "box": points, "amount": 4}
    assert client.post(_url(copy, "act"), data, **JSON).status_code == 400
    assert not PlayCopyChange.objects.filter(play_copy=copy).exists()


@pytest.mark.browser
def test_enter_in_dice_amount_spends_without_reload(transactional_db, live_server, pools):
    from playwright.sync_api import expect, sync_playwright

    copy, client, energy, _, _ = pools
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 390, "height": 800})
            page.context.add_cookies(
                [
                    {
                        "name": "sessionid",
                        "value": client.cookies["sessionid"].value,
                        "url": live_server.url,
                    }
                ]
            )
            page.goto(live_server.url + _url(copy, "play_copy"))
            box = page.locator(f'[data-pc-box="{energy}"]')
            amount = box.get_by_label("Dice to spend")
            amount.fill("4")
            amount.press("Enter")
            expect(box.locator("[data-pc-left]")).to_have_text("2 of 6 left")
            expect(amount).to_have_value("4")
            page.get_by_role("button", name="Undo").click()
            expect(box.locator("[data-pc-left]")).to_have_text("6 of 6 left")
        finally:
            browser.close()
