import pytest
from django.test import Client
from django.urls import reverse

from accounts.features import set_feature
from downtime.models import AdventureRun
from items.models import Item, ItemTag

pytestmark = pytest.mark.django_db


def builder_url(action):
    return reverse("downtime:adventure_builder", args=[action.club.slug, action.pk])


def post(client, url, operation, **fields):
    page = client.get(url)
    assert page.status_code == 200
    return client.post(
        url, {"operation": operation, "revision": page.context["revision"], **fields}
    )


def change(client, url, operation, **fields):
    response = post(client, url, operation, **fields)
    assert response.status_code == 302, response.context and response.context.get("problems")
    return response.url


def choice(client, url, label, *, target="outcome", **fields):
    return change(client, url, "choice", label=label, gate_kind="none", target=target, **fields)


def reward(client, url, label, *, position=1, weight=1, **fields):
    return change(
        client,
        f"{url}&entry=new",
        "reward",
        label=label,
        weight=weight,
        position=position,
        **{"form-TOTAL_FORMS": 1, "form-INITIAL_FORMS": 0, **fields},
    )


@pytest.mark.story("D13")
@pytest.mark.story("D14")
def test_save_reopen_and_replace_choice(login, club_admin, action, item):
    client = login(club_admin)
    url = builder_url(action)
    change(client, url, "prompt", text="Enter the tower")
    branch = choice(client, f"{url}?choice=new", "Open the door", target="prompt")
    child_key = client.get(branch).context["target"]["prompt"]
    child = f"{url}?prompt={child_key}"
    change(client, child, "prompt", text="Search the room")
    downstairs = choice(client, f"{child}&choice=new", "Look under the rug")
    reward(client, downstairs, "Old key", shown="on")
    outside = choice(client, f"{url}?choice=new", "Stay outside")
    reward(client, outside, "Apple", shown="on", weight=3)
    reward(
        client,
        outside,
        "Locked chest",
        weight=1,
        coins_gp=1,
        **{"form-0-item_id": item.pk, "form-0-quantity": 2},
    )
    page = client.get(outside)
    assert [row[0]["label"] for row in page.context["reward_rows"]] == ["Locked chest", "Apple"]
    assert b"25.0%" in page.content and b"75.0%" in page.content

    change(client, url, "save")
    root = action.prompts.get(is_root=True)
    door = root.choices.get(label="Open the door")
    kept = root.choices.get(label="Stay outside")
    assert door.next_prompt.text == "Search the room"
    assert door.next_prompt.choices.get().outcome.entries.get().label == "Old key"
    entries = list(kept.outcome.entries.order_by("order"))
    assert [(entry.label, entry.shown, entry.coins) for entry in entries] == [
        ("Locked chest", False, 100),
        ("Apple", True, 0),
    ]
    assert entries[0].items.get(item=item).quantity == 2
    assert (
        client.get(f"{url}?choice=0").context["target"]["prompt"] == f"prompt_{door.next_prompt_id}"
    )
    assert b"Locked chest" in client.get(f"{url}?choice=1").content

    change(client, f"{url}?choice=0", "remove_choice")
    replacement = choice(client, f"{url}?choice=new", "Go around")
    reward(client, replacement, "A feather", shown="on")
    change(client, url, "save")
    assert root.choices.get(label="Stay outside").pk == kept.pk
    assert root.choices.get(label="Go around").pk != door.pk
    assert not action.prompts.filter(pk=door.next_prompt_id).exists()


@pytest.mark.story("D13")
def test_invalid_save_lists_independent_problems(login, club_admin, action, club):
    client = login(club_admin)
    url = builder_url(action)
    tag = ItemTag.objects.create(club=club, name="Steel")
    selected = change(
        client,
        f"{url}?choice=new",
        "choice",
        label="Lift",
        gate_kind="tag",
        tag=tag.name,
        target="outcome",
    )
    response = post(client, url, "save")
    problems = response.context["problems"]
    assert any("prompts[0].text" in message for message in problems)
    assert any("ungated" in message for message in problems)
    assert any("outcome.entries" in message for message in problems)
    assert b"Lift" in client.get(selected).content
    assert not action.prompts.exists()


@pytest.mark.story("D13")
def test_retired_gate_and_external_edit(login, club_admin, action, club, make_adventure):
    tag = ItemTag.objects.create(club=club, name="Steel", retired=True)
    root = make_adventure(
        action,
        {
            "text": "A locked door",
            "choices": [
                {
                    "label": "Lift",
                    "gate": {"tag": tag.name},
                    "goes_to": {"outcome": {"entries": [{"label": "A crown", "weight": 1}]}},
                },
                {
                    "label": "Leave",
                    "goes_to": {"outcome": {"entries": [{"label": "A coin", "weight": 1}]}},
                },
            ],
        },
    )
    client = login(club_admin)
    url = builder_url(action)
    editor = f"{url}?choice=0"
    assert b"Steel (retired)" in client.get(editor).content
    change(
        client, editor, "choice", label="Unlock", gate_kind="tag", tag=tag.name, target="outcome"
    )
    change(client, url, "save")
    assert root.choices.get(label="Unlock").gate_tag == tag
    change(client, url, "prompt", text="Draft text")
    action.prompts.filter(is_root=True).update(text="Another admin saved this")
    result = post(client, url, "save")
    assert b"Someone changed the saved adventure" in result.content
    assert b"Draft text" in result.content
    change(client, url, "discard")
    assert b"Another admin saved this" in client.get(url).content


@pytest.mark.story("D13")
def test_unfinished_run_blocks_branch_removal(login, club_admin, action, character, make_adventure):
    ending = {"outcome": {"entries": [{"label": "A coin", "weight": 1}]}}
    root = make_adventure(
        action,
        {
            "text": "Start",
            "choices": [
                {"label": "Exit", "goes_to": ending},
                {
                    "label": "Continue",
                    "goes_to": {
                        "prompt": {
                            "text": "Inside",
                            "choices": [{"label": "Exit", "goes_to": ending}],
                        }
                    },
                },
            ],
        },
    )
    child = root.choices.get(label="Continue").next_prompt
    AdventureRun.objects.create(action=action, current_prompt=child, character=character)
    client = login(club_admin)
    url = builder_url(action)
    change(client, f"{url}?choice=1", "remove_choice")
    response = post(client, url, "save")
    assert any("1 unfinished run" in message for message in response.context["problems"])
    assert action.prompts.filter(pk=child.pk).exists()
    assert len(response.context["choices"]) == 1


@pytest.mark.story("D12")
def test_plain_rewards_are_preserved_and_metadata_edit_is_guarded(
    login, club_admin, action, entries
):
    client = login(club_admin)
    url = builder_url(action)
    edit = reverse("downtime:action_edit", args=[action.club.slug, action.pk])
    assert b"Add an adventure" in client.get(edit).content
    change(client, url, "prompt", text="Find the bakery")
    outcome = choice(client, f"{url}?choice=new", "Buy a roll")
    reward(client, outcome, "Roll")
    response = post(client, url, "save")
    assert b"Remove them first" in response.content
    assert list(action.plain_entries()) == entries
    action.plain_entries().delete()
    change(client, url, "save")
    assert b"Edit adventure" in client.get(edit).content
    result = client.post(edit, {"name": "Revised", "cost": 1, "entries-TOTAL_FORMS": 1})
    assert b"Use the adventure builder" in result.content
    assert action.entries.count() == 1
    assert client.post(edit, {"name": "Revised", "cost": 1}).status_code == 302
    action.refresh_from_db()
    assert action.name == "Revised"


@pytest.mark.story("D13")
def test_builder_checks_club_admin_on_get_and_post(
    login, club_admin, player, game_master, action, other_club_action
):
    url = builder_url(action)
    for user in (player, game_master):
        client = login(user)
        assert client.get(url).status_code == 403
        assert client.post(url).status_code == 403
    url = reverse("downtime:adventure_builder", args=[action.club.slug, other_club_action.pk])
    client = login(club_admin)
    assert client.get(url).status_code == 404
    assert client.post(url).status_code == 404


@pytest.mark.story("D22")
def test_builder_is_hidden_when_downtime_is_off(login, club_admin, action, club):
    client = login(club_admin)
    url = builder_url(action)
    change(client, url, "prompt", text="A draft to keep")
    set_feature(club, "downtime", False)
    assert client.get(url).status_code == 404
    assert client.post(url).status_code == 404
    set_feature(club, "downtime", True)
    assert b"A draft to keep" in client.get(url).content


@pytest.mark.story("D13")
def test_choice_gate_fields_and_depth_limit(login, club_admin, action, item):
    client = login(club_admin)
    url = builder_url(action)
    for depth in range(1, 4):
        change(client, url, "prompt", text=f"Prompt {depth}")
        separator = "&" if "?" in url else "?"
        branch = choice(client, f"{url}{separator}choice=new", "Continue", target="prompt")
        child_key = client.get(branch).context["target"]["prompt"]
        url = f"{builder_url(action)}?prompt={child_key}"
    new_choice = f"{url}&choice=new"
    refused = post(
        client, new_choice, "choice", label="Too deep", gate_kind="none", target="prompt"
    )
    assert "target" in refused.context["choice_form"].errors
    item_gate = change(
        client,
        new_choice,
        "choice",
        label="Use item",
        gate_kind="item_id",
        item_id=item.pk,
        target="outcome",
    )
    form = client.get(item_gate).context["choice_form"]
    assert form.initial["item_id"] == item.pk
    ability_gate = change(
        client,
        new_choice,
        "choice",
        label="Lift",
        gate_kind="ability",
        ability="strength",
        min=14,
        target="outcome",
    )
    form = client.get(ability_gate).context["choice_form"]
    assert (form.initial["ability"], form.initial["min"]) == ("strength", 14)
    for index in range(4):
        choice(client, new_choice, f"Exit {index}")
    refused = post(
        client, new_choice, "choice", label="Seventh", gate_kind="none", target="outcome"
    )
    assert refused.status_code == 400


@pytest.mark.story("D14")
def test_reward_item_choices_are_scoped(login, club_admin, action, other_club):
    client = login(club_admin)
    url = builder_url(action)
    foreign_item = Item.objects.create(club=other_club, name="Other club's key")
    outcome = choice(client, f"{url}?choice=new", "Search")
    response = post(
        client,
        f"{outcome}&entry=new",
        "reward",
        label="Key",
        weight=1,
        position=1,
        **{"form-TOTAL_FORMS": 1, "form-INITIAL_FORMS": 0, "form-0-item_id": foreign_item.pk},
    )
    assert response.context["reward_items"].errors[0]["item_id"]
    assert not client.get(outcome).context["reward_rows"]


@pytest.mark.story("D14")
@pytest.mark.browser
def test_build_outcomes_without_javascript(transactional_db, live_server, club_admin, action):
    from playwright.sync_api import expect, sync_playwright

    client = Client()
    client.force_login(club_admin)
    edit = reverse("downtime:action_edit", args=[action.club.slug, action.pk])

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(
            java_script_enabled=False, viewport={"width": 390, "height": 800}
        )
        context.add_cookies(
            [
                {
                    "name": "sessionid",
                    "value": client.cookies["sessionid"].value,
                    "url": live_server.url,
                }
            ]
        )
        page = context.new_page()
        page.goto(live_server.url + edit)
        page.get_by_role("link", name="Add an adventure").click()
        page.get_by_label("Prompt text").fill("Two paths lead away")
        page.get_by_role("button", name="Update prompt").click()

        for label, rewards in [
            ("Take the bridge", [("A copper coin", 3, True), ("Hidden gem", 1, False)]),
            ("Take the path", [("An apple", 1, True)]),
        ]:
            page.get_by_role("link", name="Add choice").click()
            page.locator("#choice_label").fill(label)
            page.get_by_role("button", name="Create choice").click()
            for name, weight, shown in rewards:
                page.get_by_role("link", name="Add reward").click()
                page.get_by_label("Reward label").fill(name)
                page.get_by_label("Weight").fill(str(weight))
                page.get_by_label("Show to players").set_checked(shown)
                page.get_by_role("button", name="Create reward").click()

        page.get_by_role("button", name="Save adventure").click()
        page.get_by_role("link", name="Take the path").click()
        expect(page.get_by_role("row", name="An apple 100.0% Yes")).to_be_visible()
        page.get_by_role("link", name="Take the bridge").click()
        expect(page.get_by_role("row", name="Hidden gem 25.0% No")).to_be_visible()
        expect(page.get_by_role("row", name="A copper coin 75.0% Yes")).to_be_visible()
        page.get_by_role("link", name="Hidden gem").click()
        expect(page.get_by_label("Show to players")).not_to_be_checked()
        browser.close()


@pytest.mark.story("U398")
@pytest.mark.django_db
def test_gate_tag_matches_stored_name_ignoring_case(club):
    from downtime.adventure.builder_forms import ChoiceForm

    ItemTag.objects.create(club=club, name="weapon", retired=True)
    form = ChoiceForm(
        None, club=club, may_add_prompt=False, choice={"gate": {"tag": "Weapon"}, "label": "x"}
    )
    assert ("weapon", "weapon (retired)") in form.fields["tag"].choices
    assert form.initial["tag"] == "weapon"
