"""Tests for the shared item picker widget in quest forms."""

import pytest
from django.urls import reverse

from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item
from items.widgets import ItemMultiPickerWidget, ItemPickerWidget
from ledger.tests.helpers import coin_plain
from quests.forms import RequirementForm, RewardForm
from quests.models import Quest, QuestRequirement, QuestReward

pytestmark = pytest.mark.django_db


def _url(name, club, *args):
    return reverse(f"quests:{name}", args=[club.slug, *args])


@pytest.fixture
def req_item(club):
    """Item for requirements."""
    return Item.objects.create(club=club, name="Wolf Pelt", value_cp=100)


@pytest.fixture
def req_item_2(club):
    """Second item for requirements."""
    return Item.objects.create(club=club, name="Bear Pelt", value_cp=200)


@pytest.fixture
def reward_item(club):
    """Item for rewards."""
    return Item.objects.create(club=club, name="Healing Potion", value_cp=5000)


@pytest.fixture
def stacked_reward_item(club):
    """Stacked item for rewards."""
    return Item.objects.create(
        club=club, name="Arrow", value_cp=2000, is_stacked=True, value_units=20, unit_name="arrow"
    )


@pytest.fixture
def quest(club, req_item, reward_item):
    """Quest with requirements and rewards."""
    q = Quest.objects.create(club=club, name="Test Quest", description="Test")
    QuestRequirement.objects.create(quest=q, item=req_item, quantity=2)
    QuestReward.objects.create(quest=q, item=reward_item, quantity=1)
    QuestReward.objects.create(quest=q, coins=1000)
    return q


@pytest.mark.story("S3")
def test_requirement_form_uses_item_picker_widget(club):
    """RequirementForm's item field uses ItemPickerWidget."""
    form = RequirementForm(club=club)
    assert isinstance(form.fields["item"].widget, ItemPickerWidget)
    assert form.fields["item"].widget.club == club


@pytest.mark.story("S3")
def test_reward_form_uses_item_picker_widget(club):
    """RewardForm's item field uses ItemPickerWidget."""
    form = RewardForm(club=club)
    assert isinstance(form.fields["item"].widget, ItemPickerWidget)
    assert form.fields["item"].widget.club == club


@pytest.mark.story("S3")
def test_requirement_form_queryset_club_scoped(club, other_club, req_item):
    """RequirementForm's item queryset is club-scoped."""
    Item.objects.create(club=other_club, name="Foreign Item", value_cp=100)
    fresh = Item.objects.create(club=club, name="Local Item", value_cp=200)

    form = RequirementForm(club=club)
    qs = form.fields["item"].queryset
    assert list(qs) == [fresh, req_item]


@pytest.mark.story("S3")
def test_saved_requirement_data_identical(club_admin_client, club, req_item):
    """POSTing to create a quest saves requirement data identically to before."""
    data = {
        "name": "Test Quest",
        "description": "Test",
        "req-TOTAL_FORMS": "1",
        "req-INITIAL_FORMS": "0",
        "req-MIN_NUM_FORMS": "0",
        "req-MAX_NUM_FORMS": "1000",
        "req-0-item": req_item.pk,
        "req-0-quantity": "2",
        "rew-TOTAL_FORMS": "1",
        "rew-INITIAL_FORMS": "0",
        "rew-MIN_NUM_FORMS": "0",
        "rew-MAX_NUM_FORMS": "1000",
        "rew-0-coins_pp": "1",
    }
    response = club_admin_client.post(_url("create", club), data)
    assert response.status_code == 302

    q = Quest.objects.get(name="Test Quest")
    req = QuestRequirement.objects.get(quest=q)
    assert req.item == req_item
    assert req.quantity == 2


@pytest.mark.story("S3")
def test_saved_reward_data_identical(club_admin_client, club, reward_item):
    """POSTing to create a quest saves reward data identically to before."""
    data = {
        "name": "Test Quest",
        "description": "Test",
        "req-TOTAL_FORMS": "1",
        "req-INITIAL_FORMS": "0",
        "req-MIN_NUM_FORMS": "0",
        "req-MAX_NUM_FORMS": "1000",
        "req-0-item": reward_item.pk,
        "req-0-quantity": "1",
        "rew-TOTAL_FORMS": "2",
        "rew-INITIAL_FORMS": "0",
        "rew-MIN_NUM_FORMS": "0",
        "rew-MAX_NUM_FORMS": "1000",
        "rew-0-item": reward_item.pk,
        "rew-0-quantity": "3",
        "rew-0-coins_pp": "",
        "rew-1-coins_gp": "5",
    }
    response = club_admin_client.post(_url("create", club), data)
    assert response.status_code == 302

    q = Quest.objects.get(name="Test Quest")
    rewards = list(q.rewards.order_by("pk"))
    assert rewards[0].item == reward_item
    assert rewards[0].quantity == 3
    assert rewards[0].coins == 0
    assert rewards[1].item is None
    assert rewards[1].quantity == 0
    assert rewards[1].coins == 500


@pytest.mark.story("S3")
def test_quest_create_page_renders_picker_widget(club_admin_client, club):
    """The quest create page renders the picker widget for requirements and rewards."""
    url = _url("create", club)
    response = club_admin_client.get(url)
    assert response.status_code == 200

    html = response.content.decode()
    # Widget renders search input and hidden input; the quest rows use a short
    # placeholder so it is not clipped on narrow screens (390 px).
    assert 'type="search"' in html
    assert 'placeholder="Search items..."' in html
    # Multiple item fields (requirements and rewards)
    assert html.count('name="req-0-item"') >= 1
    assert html.count('name="rew-0-item"') >= 1
    assert 'type="hidden"' in html


@pytest.mark.story("S3")
def test_quest_edit_page_renders_picker_widget(club_admin_client, club, quest):
    """The quest edit page renders the picker widget for requirements and rewards."""
    url = _url("edit", club, quest.pk)
    response = club_admin_client.get(url)
    assert response.status_code == 200

    html = response.content.decode()
    assert 'type="search"' in html
    assert 'placeholder="Search items..."' in html


@pytest.mark.story("S3")
def test_requirement_form_shows_item_value_on_each_row(club_admin_client, club, quest):
    """Each requirement row shows the item's value."""
    url = _url("edit", club, quest.pk)
    response = club_admin_client.get(url)
    html = response.content.decode()

    # The item value should be displayed (100 cp = 1 gp)
    assert "Value:" in html
    assert "1 gp" in html


@pytest.mark.story("S3")
def test_reward_form_shows_item_value_on_each_row(club_admin_client, club, quest, reward_item):
    """Each reward row shows the item's value."""
    url = _url("edit", club, quest.pk)
    response = club_admin_client.get(url)
    html = response.content.decode()

    # The reward item value should be displayed (5000 cp = 50 gp)
    assert "Value:" in html
    assert "50 gp" in html


@pytest.mark.story("S3")
def test_reward_total_shown(club_admin_client, club, quest, reward_item):
    """A reward total (sum of item value x quantity) is shown under the rewards."""
    url = _url("edit", club, quest.pk)
    response = club_admin_client.get(url)
    html = coin_plain(response.content.decode())

    # Reward total: 5000 cp * 1 = 5000 cp = 50 gp
    assert "Reward total:" in html
    assert "50 gp" in html


@pytest.mark.story("S3")
def test_reward_total_excludes_coins_only_rewards(club_admin_client, club, reward_item):
    """Coins-only rewards contribute zero to the item-value total."""
    data = {
        "name": "Test Quest",
        "description": "Test",
        "req-TOTAL_FORMS": "1",
        "req-INITIAL_FORMS": "0",
        "req-MIN_NUM_FORMS": "0",
        "req-MAX_NUM_FORMS": "1000",
        "req-0-item": reward_item.pk,
        "req-0-quantity": "1",
        "rew-TOTAL_FORMS": "2",
        "rew-INITIAL_FORMS": "0",
        "rew-MIN_NUM_FORMS": "0",
        "rew-MAX_NUM_FORMS": "1000",
        "rew-0-item": reward_item.pk,
        "rew-0-quantity": "2",
        "rew-0-coins_pp": "",
        "rew-1-coins_gp": "10",
    }
    response = club_admin_client.post(_url("create", club), data)
    assert response.status_code == 302

    q = Quest.objects.get(name="Test Quest")
    url = _url("edit", club, q.pk)
    response = club_admin_client.get(url)
    html = coin_plain(response.content.decode())

    # Reward total: 5000 cp * 2 = 10000 cp = 100 gp (coins-only reward contributes 0)
    assert "Reward total:" in html
    assert "100 gp" in html


@pytest.mark.story("S3")
def test_reward_total_with_stacked_item(club_admin_client, club, stacked_reward_item):
    """Stacked items show correct value in reward total."""
    data = {
        "name": "Test Quest",
        "description": "Test",
        "req-TOTAL_FORMS": "1",
        "req-INITIAL_FORMS": "0",
        "req-MIN_NUM_FORMS": "0",
        "req-MAX_NUM_FORMS": "1000",
        "req-0-item": stacked_reward_item.pk,
        "req-0-quantity": "1",
        "rew-TOTAL_FORMS": "1",
        "rew-INITIAL_FORMS": "0",
        "rew-MIN_NUM_FORMS": "0",
        "rew-MAX_NUM_FORMS": "1000",
        "rew-0-item": stacked_reward_item.pk,
        "rew-0-quantity": "10",
        "rew-0-coins_pp": "",
    }
    response = club_admin_client.post(_url("create", club), data)
    assert response.status_code == 302

    q = Quest.objects.get(name="Test Quest")
    url = _url("edit", club, q.pk)
    response = club_admin_client.get(url)
    html = coin_plain(response.content.decode())

    # Stacked item: 2000 cp for 20 arrows = 100 cp per arrow
    # Quantity 10 = 1000 cp = 10 gp
    assert "Reward total:" in html
    assert "10 gp" in html


@pytest.mark.story("S3")
def test_widget_search_url_includes_club_slug(club):
    """The widget's search URL includes the club slug."""
    form = RequirementForm(club=club)
    widget = form.fields["item"].widget
    context = widget.get_context("item", None, {})
    assert f"/c/{club.slug}/items/picker/search/" in context["widget"]["search_url"]


@pytest.mark.story("S3")
def test_requirement_form_validation_unchanged(club_admin_client, club, req_item):
    """RequirementForm validation works identically to before."""
    data = {
        "name": "Test Quest",
        "description": "Test",
        "req-TOTAL_FORMS": "1",
        "req-INITIAL_FORMS": "0",
        "req-MIN_NUM_FORMS": "0",
        "req-MAX_NUM_FORMS": "1000",
        "req-0-item": req_item.pk,
        "req-0-quantity": "1",
        "rew-TOTAL_FORMS": "1",
        "rew-INITIAL_FORMS": "0",
        "rew-MIN_NUM_FORMS": "0",
        "rew-MAX_NUM_FORMS": "1000",
        "rew-0-coins_gp": "1",
    }

    # Valid submission
    response = club_admin_client.post(_url("create", club), data)
    assert response.status_code == 302

    # Invalid item (non-existent PK) should fail
    data["req-0-item"] = "99999"
    response = club_admin_client.post(_url("create", club), data)
    assert response.status_code == 200
    assert "reqs" in response.context
    assert any(f.errors for f in response.context["reqs"].forms)


@pytest.mark.story("S3")
def test_reward_form_validation_unchanged(club_admin_client, club, reward_item):
    """RewardForm validation works identically to before."""
    data = {
        "name": "Test Quest",
        "description": "Test",
        "req-TOTAL_FORMS": "1",
        "req-INITIAL_FORMS": "0",
        "req-MIN_NUM_FORMS": "0",
        "req-MAX_NUM_FORMS": "1000",
        "req-0-item": reward_item.pk,
        "req-0-quantity": "1",
        "rew-TOTAL_FORMS": "1",
        "rew-INITIAL_FORMS": "0",
        "rew-MIN_NUM_FORMS": "0",
        "rew-MAX_NUM_FORMS": "1000",
        "rew-0-item": reward_item.pk,
        "rew-0-quantity": "2",
        "rew-0-coins_pp": "",
    }

    # Valid submission
    response = club_admin_client.post(_url("create", club), data)
    assert response.status_code == 302

    # Reward row with quantity but no item and no coins should fail
    data["rew-0-item"] = ""
    data["rew-0-quantity"] = "1"
    data["rew-0-coins_pp"] = ""
    response = club_admin_client.post(_url("create", club), data)
    assert response.status_code == 200
    assert "rews" in response.context
    assert any(f.errors for f in response.context["rews"].forms)


@pytest.mark.story("S3")
def test_retired_item_not_offered_and_rejected(club_admin_client, club, req_item, reward_item):
    """Retired items are not offered in the picker and rejected if submitted."""
    retired = Item.objects.create(club=club, name="Old Item", value_cp=1, retired=True)

    # Check retired item not in form choices
    url = _url("create", club)
    response = club_admin_client.get(url)
    # The widget's no-JS fallback select should not include retired items
    # For the widget, the queryset should exclude retired items
    from quests.forms import RequirementForm

    form = RequirementForm(club=club)
    qs = form.fields["item"].queryset
    assert retired not in qs
    assert req_item in qs

    # Submit with retired item should fail
    data = {
        "name": "Test Quest",
        "description": "Test",
        "req-TOTAL_FORMS": "1",
        "req-INITIAL_FORMS": "0",
        "req-MIN_NUM_FORMS": "0",
        "req-MAX_NUM_FORMS": "1000",
        "req-0-item": retired.pk,
        "req-0-quantity": "1",
        "rew-TOTAL_FORMS": "1",
        "rew-INITIAL_FORMS": "0",
        "rew-MIN_NUM_FORMS": "0",
        "rew-MAX_NUM_FORMS": "1000",
        "rew-0-coins_gp": "1",
    }
    response = club_admin_client.post(url, data)
    assert response.status_code == 200
    assert not Quest.objects.filter(name="Test Quest").exists()


@pytest.mark.story("S3")
def test_existing_retired_item_kept_on_edit(club_admin_client, club, quest, req_item, reward_item):
    """Existing retired item is kept in queryset on edit."""
    req_item.retired = True
    req_item.save()

    url = _url("edit", club, quest.pk)
    response = club_admin_client.get(url)
    assert response.status_code == 200

    # The existing retired item should still be in the queryset for this form
    from quests.forms import RequirementForm

    form = RequirementForm(instance=quest.requirements.first(), club=club)
    qs = form.fields["item"].queryset
    assert req_item in qs

    # Submit with same data should succeed
    req = quest.requirements.get()
    rews = list(quest.rewards.order_by("pk"))
    data = {
        "name": "Renamed",
        "description": "",
        "req-TOTAL_FORMS": "1",
        "req-INITIAL_FORMS": "1",
        "req-0-id": req.pk,
        "req-0-quest": quest.pk,
        "req-0-item": req_item.pk,
        "req-0-quantity": "3",
        "rew-TOTAL_FORMS": len(rews),
        "rew-INITIAL_FORMS": len(rews),
    }
    for i, r in enumerate(rews):
        data[f"rew-{i}-id"] = r.pk
        data[f"rew-{i}-quest"] = quest.pk
        data[f"rew-{i}-item"] = r.item_id or ""
        data[f"rew-{i}-quantity"] = r.quantity
        data[f"rew-{i}-coins_pp"] = "1" if r.coins else ""
    response = club_admin_client.post(url, data)
    assert response.status_code == 302
    assert QuestRequirement.objects.get(pk=req.pk).quantity == 3
    quest.refresh_from_db()
    assert quest.name == "Renamed"


@pytest.mark.story("S3")
def test_widget_selected_state_shows_selected_item(club):
    """The widget renders the selected item's name, symbol and value for a saved row."""
    item = Item.objects.create(club=club, name="Wolf Pelt", symbol="🐺", value_cp=100)
    widget = ItemPickerWidget(club=club)
    context = widget.get_context("item", item.pk, {"id": "item_picker_requirement"})

    assert context["widget"]["selected_items"] == [
        {
            "pk": item.pk,
            "name": "Wolf Pelt",
            "symbol": "🐺",
            "value": "1 gp",
            "rarity": "",
            "tags": [],
        }
    ]

    html = widget.render("item", item.pk, {"id": "item_picker_requirement"})
    assert "wm-item-picker-selected" in html
    assert "Wolf Pelt" in html
    assert "🐺" in html
    assert "1 gp" in html
    # With a single item picked, the search box is hidden
    assert '<div class="wm-item-picker-search" hidden>' in html


@pytest.mark.story("S3")
def test_widget_selected_state_shows_value_without_symbol(club):
    """Items without a symbol still show name and value in the selected state."""
    item = Item.objects.create(club=club, name="Rope", value_cp=100)
    widget = ItemPickerWidget(club=club)
    html = widget.render("item", item.pk, {"id": "item_picker"})

    assert "Rope" in html
    assert "1 gp" in html
    assert "wm-item-symbol-empty" in html


@pytest.mark.story("S3")
def test_widget_empty_row_shows_search_box(club):
    """With no item selected, the widget shows the search box and no selected block."""
    widget = ItemPickerWidget(club=club)
    context = widget.get_context("item", None, {"id": "item_picker"})

    assert context["widget"]["selected_items"] == []
    html = widget.render("item", None, {"id": "item_picker"})

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    assert soup.select_one(".wm-item-picker-selected") is None
    search = soup.select_one(".wm-item-picker-search")
    assert search is not None
    assert not search.has_attr("hidden")


@pytest.mark.story("S3")
def test_widget_selected_state_includes_retired_current_item(club):
    """A retired item that is still the current value still shows in the selected state."""
    item = Item.objects.create(club=club, name="Old Pelt", symbol="🦥", value_cp=10, retired=True)
    widget = ItemPickerWidget(club=club)
    context = widget.get_context("item", item.pk, {"id": "item_picker"})

    assert len(context["widget"]["selected_items"]) == 1
    assert context["widget"]["selected_items"][0]["name"] == "Old Pelt"
    assert context["widget"]["selected_items"][0]["value"] == "1 sp"


@pytest.mark.story("S3")
def test_widget_bad_value_yields_no_selected_state(club):
    """An unparseable value yields an empty selected state instead of an error."""
    widget = ItemPickerWidget(club=club)
    for bad in (None, "", "not-an-id", "5,x", ["not-an-id"]):
        context = widget.get_context("item", bad, {"id": "item_picker"})
        assert context["widget"]["selected_items"] == []


@pytest.mark.story("S3")
def test_widget_without_club_does_not_error_or_leak():
    """A club-less widget renders no selected state and no search URL."""
    widget = ItemPickerWidget()
    context = widget.get_context("item", 5, {"id": "item_picker"})

    assert context["widget"]["selected_items"] == []
    assert context["widget"]["search_url"] == ""

    html = widget.render("item", 5, {"id": "item_picker"})
    assert "wm-item-picker-selected" not in html


@pytest.mark.story("S3")
def test_multi_widget_selected_items(club):
    """The multi-pick widget renders one selected entry per selected item."""
    item1 = Item.objects.create(club=club, name="Wolf Pelt", symbol="🐺", value_cp=100)
    item2 = Item.objects.create(club=club, name="Bear Pelt", value_cp=200)
    widget = ItemMultiPickerWidget(club=club)

    context = widget.get_context("items", [item1.pk, item2.pk], {"id": "item_picker_multi"})
    assert [entry["pk"] for entry in context["widget"]["selected_items"]] == [item1.pk, item2.pk]
    assert context["widget"]["selected_items"][0]["value"] == "1 gp"
    assert context["widget"]["selected_items"][1]["value"] == "2 gp"

    # A comma-separated string value (as format_value produces) parses too
    context = widget.get_context("items", f"{item1.pk},{item2.pk}", {"id": "item_picker_multi"})
    assert [entry["pk"] for entry in context["widget"]["selected_items"]] == [item1.pk, item2.pk]

    html = widget.render("items", [item1.pk, item2.pk], {"id": "item_picker_multi"})
    assert html.count("wm-item-picker-chip") == 2
    assert "Wolf Pelt" in html and "Bear Pelt" in html
    # Multi-pick keeps the search box visible
    assert '<div class="wm-item-picker-search" hidden>' not in html


@pytest.mark.story("U566")
def test_nojs_fallback_shows_message_only(club, req_item):
    """The <noscript> block holds the message and no select; the chip shows the current item."""
    widget = ItemPickerWidget(club=club)
    html = widget.render("item", req_item.pk, {"id": "item_picker"})

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    noscript = soup.select_one("noscript")
    assert noscript is not None
    assert "Turn on JavaScript to search for items" in noscript.get_text()
    assert noscript.select_one("select") is None
    assert noscript.select_one("option") is None
    # The chip shows the current item outside the noscript block.
    chip = soup.select_one(".wm-item-picker-chip")
    assert chip is not None
    assert req_item.name in chip.get_text(" ", strip=True)


@pytest.mark.story("S3")
def test_quest_edit_page_shows_selected_item(club_admin_client, club, quest):
    """The edit page shows the saved requirement item in the picker's selected state."""
    url = _url("edit", club, quest.pk)
    response = club_admin_client.get(url)
    assert response.status_code == 200

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(response.content.decode(), "html.parser")
    selected = soup.select_one(".wm-item-picker-selected")
    assert selected is not None
    assert quest.requirements.first().item.name in selected.get_text(" ", strip=True)
    assert "1 gp" in selected.get_text(" ", strip=True)
    # Search box hidden for the picked row
    search = soup.select_one(".wm-item-picker-search")
    assert search is not None and search.has_attr("hidden")


@pytest.mark.story("S3")
def test_quest_edit_page_shows_search_box_for_empty_rows(club_admin_client, club, quest):
    """A requirement row with no item still shows the search box."""
    url = _url("edit", club, quest.pk)
    response = club_admin_client.get(url)
    assert response.status_code == 200

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(response.content.decode(), "html.parser")
    # The first picked row hides its search, empty rows keep it visible
    searches = soup.select(".wm-item-picker-search")
    assert len(searches) >= 2
    visible = [s for s in searches if not s.has_attr("hidden")]
    assert len(visible) >= 1


@pytest.mark.story("S3")
def test_quest_create_page_shows_search_boxes(club_admin_client, club):
    """The new quest page shows only search boxes (no saved items yet)."""
    url = _url("create", club)
    response = club_admin_client.get(url)
    assert response.status_code == 200

    html = response.content.decode()
    assert "wm-item-picker-selected" not in html
    assert html.count('placeholder="Search items..."') >= 6


@pytest.mark.story("S3")
def test_quest_edit_modal_shows_selected_item(club_admin_client, club, quest):
    """The HTMX-rendered edit modal shows the saved requirement item."""
    url = _url("edit", club, quest.pk)
    response = club_admin_client.get(url, HTTP_HX_REQUEST="true")
    assert response.status_code == 200

    html = response.content.decode()
    assert quest.requirements.first().item.name in html
    assert "wm-item-picker-selected" in html
    assert "1 gp" in html
    # Django {# #} comments must not leak into rendered HTML
    assert "{#" not in html
    assert "#}" not in html


@pytest.mark.story("U212")
def test_requirement_form_accepts_generated_item(club):
    """RequirementForm accepts a generated item pk."""
    base = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    form = RequirementForm(data={"item": str(gen.pk), "quantity": "1"}, club=club)
    assert form.is_valid(), form.errors


@pytest.mark.story("U212")
def test_reward_form_accepts_generated_item(club):
    """RewardForm accepts a generated item pk."""
    base = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    form = RewardForm(data={"item": str(gen.pk), "quantity": "1"}, club=club)
    assert form.is_valid(), form.errors


@pytest.mark.story("U212")
def test_requirement_exact_base_item_not_met_by_generated(club, character):
    """A requirement for base 'Longsword' is not met by 'Longsword +1'."""
    from quests.models import QuestRequirement
    from quests.services import missing_items

    base = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    q = Quest.objects.create(club=club, name="Test", description="Test")
    QuestRequirement.objects.create(quest=q, item=base, quantity=1)

    # Character holds only the generated item, not the base
    from ledger.services import Line, record

    record(character, "award", [Line(item=gen, quantity=1)])

    # The base item should still be missing
    missing = missing_items(q, character)
    assert base in [item for item, _qty in missing]


@pytest.mark.story("U212")
def test_requirement_generated_item_not_met_by_base(club, character):
    """A requirement for 'Longsword +1' is not met by base 'Longsword'."""
    from quests.models import QuestRequirement
    from quests.services import missing_items

    base = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    q = Quest.objects.create(club=club, name="Test", description="Test")
    QuestRequirement.objects.create(quest=q, item=gen, quantity=1)

    # Character holds only the base item, not the generated one
    from ledger.services import Line, record

    record(character, "award", [Line(item=base, quantity=1)])

    # The generated item should still be missing
    missing = missing_items(q, character)
    assert gen in [item for item, _qty in missing]


@pytest.mark.story("U212")
def test_second_club_generated_item_refused(club, other_club):
    """Another club's generated item pk is refused by requirement and reward forms."""
    base = Item.objects.create(club=other_club, name="Foreign Sword", value_cp=1500)
    enchantment = make_enchantment(other_club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    form = RequirementForm(data={"item": str(gen.pk), "quantity": "1"}, club=club)
    assert not form.is_valid()

    form = RewardForm(data={"item": str(gen.pk), "quantity": "1"}, club=club)
    assert not form.is_valid()
