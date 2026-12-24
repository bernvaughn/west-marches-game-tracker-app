import pytest
from django.urls import reverse
from django.utils import timezone

from quests.models import Quest, QuestCompletion


def _url(name, *args):
    return reverse(f"quests:{name}", args=["club-a", *args])


def _body(client, quest):
    return client.get(_url("detail", quest.pk)).content.decode()


@pytest.mark.story("U55")
def test_card_lists_counts_and_missing(login, player, quest, character, item, give):
    item.symbol = "X"
    item.save()
    give(character, item, 1)
    body = _body(login(player), quest)
    assert 'id="turn-in"' in body
    assert character.name in body
    assert "wm-item-symbol" in body
    assert "wm-quest-turnin-missing" in body
    assert "Missing" in body
    assert "disabled" in body.split('id="turn-in"')[1]


@pytest.mark.story("U55")
def test_enabled_when_ready_and_post_turns_in(login, player, quest, character, item, give):
    give(character, item, 2)
    c = login(player)
    card = _body(c, quest).split('id="turn-in"')[1]
    assert "disabled" not in card
    assert "OK" in card
    c.post(_url("turn_in", quest.pk))
    assert QuestCompletion.objects.filter(quest=quest).count() == 1


@pytest.mark.story("U55")
def test_disabled_when_full(login, player, quest, character, item, give, other_player, club):
    from accounts.models import Membership
    from player_characters.models import Character

    owner = Membership.objects.get(user=other_player, club=club)
    other = Character.objects.create(club=club, owner=owner, name="Other")
    give(character, item, 2)
    quest.max_completions = 1
    quest.save()
    QuestCompletion.objects.create(quest=quest, character=other, date=timezone.localdate())
    card = _body(login(player), quest).split('id="turn-in"')[1]
    assert "This quest is full." in card
    assert "disabled" in card


@pytest.mark.story("U55")
def test_disabled_when_limit_reached(login, player, quest, character, item, give):
    give(character, item, 4)
    quest.max_per_character = 1
    quest.save()
    c = login(player)
    c.post(_url("turn_in", quest.pk))
    card = _body(c, quest).split('id="turn-in"')[1]
    assert "maximum number of times" in card
    assert "disabled" in card


@pytest.mark.story("U55")
def test_no_character(login, other_player, club, quest):
    from accounts.models import Membership, User

    user = User.objects.create_user("nochar@example.com", password="x", display_name="N")
    Membership.objects.create(user=user, club=club)
    body = _body(login(user), quest)
    card = body.split('id="turn-in"')[1]
    assert "You have no character in this club." in card
    assert "Turn in as" not in card
    # Detail page has the h2 title exactly once even with no character
    assert card.count('<h2 id="turn-in-title" class="h4">Turn in</h2>') == 1


@pytest.mark.story("U55")
def test_notice_icons_on_board_and_cross_club(login, player, quest, item, other_club_quest):
    item.symbol = "Z"
    item.save()
    c = login(player)
    assert "wm-item-symbol" in c.get(_url("index")).content.decode()
    assert "wm-item-symbol" in _body(c, quest)
    assert c.get(_url("detail", other_club_quest.pk)).status_code == 404
    assert other_club_quest.name not in c.get(_url("index")).content.decode()


@pytest.mark.story("U55")
def test_rewards_section_shown_when_quest_has_rewards(login, player, quest, character, item, give):
    give(character, item, 2)
    c = login(player)
    body = _body(c, quest)
    assert "wm-quest-rewards" in body
    assert "Rewards" in body


@pytest.mark.story("U55")
def test_rewards_show_coins_formatted_with_coins_filter(
    login, player, quest, character, item, give
):
    give(character, item, 2)
    c = login(player)
    body = _body(c, quest)
    assert "coin coin-" in body


@pytest.mark.story("U55")
def test_rewards_show_item_with_quantity_and_name(
    login, player, quest, character, item, reward_item, give
):
    give(character, item, 2)
    c = login(player)
    body = _body(c, quest)
    assert reward_item.name in body
    assert "1 x" in body


@pytest.mark.story("U55")
def test_rewards_section_hidden_when_no_rewards(login, player, club, character, item, give):
    quest = Quest.objects.create(club=club, name="No Reward Quest")
    from quests.models import QuestRequirement

    QuestRequirement.objects.create(quest=quest, item=item, quantity=1)
    give(character, item, 1)
    c = login(player)
    body = _body(c, quest)
    assert "wm-quest-rewards" not in body


@pytest.mark.story("U55")
def test_rewards_read_only_no_interactive_elements(login, player, quest, character, item, give):
    give(character, item, 2)
    c = login(player)
    body = _body(c, quest)
    start = body.index('class="wm-quest-rewards"')
    end = body.index("<form", start)
    rewards_section = body[start:end]
    assert "<form" not in rewards_section
    assert "<button" not in rewards_section
    assert "<input" not in rewards_section
    # The info icon (wm-item-info) is an <a> tag but it's intentional - opens modal, no form action
    # Check that any <a> tags are only the info icon
    import re

    links = re.findall(r"<a\b[^>]*>", rewards_section)
    for link in links:
        assert "wm-item-info" in link, f"Unexpected link in rewards section: {link}"


@pytest.mark.story("U55")
def test_detail_page_shows_item_names_in_requirements_rewards(
    login, player, club, character, item, reward_item, give
):
    """Plain GET test: item names from items/_item_name.html in requirements/rewards."""
    from quests.models import QuestRequirement, QuestReward

    # Create a quest with both requirements and rewards
    quest = Quest.objects.create(
        club=club, name="Detail Quest", start_date=timezone.localdate() - timezone.timedelta(days=1)
    )
    QuestRequirement.objects.create(quest=quest, item=item, quantity=2)
    QuestReward.objects.create(quest=quest, item=reward_item, quantity=1)
    QuestReward.objects.create(quest=quest, coins=500)

    give(character, item, 1)

    body = _body(login(player), quest)

    # Assert requirement item name in turn-in table (items/_item_name.html with info=True)
    assert item.name in body
    # Assert reward item name appears in rewards list (rendered via items/_item_name.html)
    assert reward_item.name in body
    # Assert the wm-item-symbol class appears if items have symbols
    if item.symbol:
        assert 'class="wm-item-symbol"' in body
    if reward_item.symbol:
        assert 'class="wm-item-symbol"' in body
    # Assert the info link appears for requirement items (info=True)
    # The class is "wm-item-info no-print" so check for wm-item-info as substring
    assert "wm-item-info" in body
    assert f'href="{reverse("items:detail", args=["club-a", item.pk])}"' in body
    assert f'hx-get="{reverse("items:details_modal", args=["club-a", item.pk])}"' in body


def _dashboard_turnin_url(quest_pk):
    return reverse("accounts:dashboard_quest_turnin", args=["club-a", quest_pk])


@pytest.mark.django_db
@pytest.mark.story("S4")
def test_dashboard_modal_has_header_close_and_cancel(login, player, quest, character, item, give):
    """Dashboard turn-in modal has modal-header, btn-close,
    modal-footer, title, and Cancel button."""
    give(character, item, 2)
    c = login(player)
    response = c.get(_dashboard_turnin_url(quest.pk))
    assert response.status_code == 200
    body = response.content.decode()

    # Modal frame elements
    assert "modal-header" in body
    assert "btn-close" in body
    assert "modal-footer" in body

    # Title includes quest name
    assert "Turn in: Pelts for the Tanner" in body

    # Cancel button with data-bs-dismiss
    assert 'data-bs-dismiss="modal"' in body
    assert "Cancel" in body

    # No nested card border on the turn-in section
    turn_in_section = body.split('id="turn-in"')[1]
    assert 'class="wm-quest-turnin wm-quest-turnin--modal"' in turn_in_section
    assert " card " not in turn_in_section  # no .card class


@pytest.mark.django_db
@pytest.mark.story("S4")
def test_dashboard_modal_submit_button_in_footer_disabled_when_blocked(
    login, player, quest, character
):
    """Submit button is in modal footer and disabled when blocked."""
    c = login(player)
    response = c.get(_dashboard_turnin_url(quest.pk))
    assert response.status_code == 200
    body = response.content.decode()

    # Blocked reason shown
    assert "Missing" in body
    # Submit button in footer, disabled with aria-describedby
    assert (
        'class="btn btn-primary" type="submit" disabled aria-describedby="turn-in-reason"' in body
    )
    assert "Turn in as" in body


@pytest.mark.django_db
@pytest.mark.story("S4")
def test_dashboard_modal_submit_enabled_when_ready(login, player, quest, character, item, give):
    """Submit button is enabled when character has required items."""
    give(character, item, 2)
    c = login(player)
    response = c.get(_dashboard_turnin_url(quest.pk))
    assert response.status_code == 200
    body = response.content.decode()

    # Submit button in footer, enabled (no disabled attr)
    assert 'class="btn btn-primary" type="submit">' in body
    assert "Turn in as" in body


@pytest.mark.django_db
@pytest.mark.story("S4")
def test_dashboard_modal_no_submit_for_dead_character(login, player, quest, character, item, give):
    """Dead character gives modal with no submit button (like the old card)."""
    character.died_on = timezone.localdate()
    character.save(update_fields=["died_on"])
    c = login(player)
    response = c.get(_dashboard_turnin_url(quest.pk))
    assert response.status_code == 200
    body = response.content.decode()

    # Dead character reason shown
    assert "died" in body.lower()
    # No submit button - only Cancel
    assert 'type="submit"' not in body
    assert "Cancel" in body


@pytest.mark.django_db
@pytest.mark.story("U55")
def test_detail_page_dead_character_still_has_heading(login, player, quest, character, item, give):
    """Dead character on detail page still shows the Turn in heading."""
    character.died_on = timezone.localdate()
    character.save(update_fields=["died_on"])
    c = login(player)
    body = _body(c, quest)
    card = body.split('id="turn-in"')[1]
    # Heading present exactly once on detail page
    assert card.count('<h2 id="turn-in-title" class="h4">Turn in</h2>') == 1
    # No form/button (blocked by buy_block_reason)
    assert 'type="submit"' not in card


@pytest.mark.django_db
@pytest.mark.story("U55")
def test_detail_page_unchanged_still_has_card_and_in_card_button(
    login, player, quest, character, item, give
):
    """Quest detail page /quests/<id>/ still renders the card with in-card button."""
    give(character, item, 2)
    c = login(player)
    body = _body(c, quest)

    # Detail page has the card class
    assert 'class="wm-quest-turnin card"' in body
    # Has the in-card form and button
    assert f'hx-post="/c/club-a/quests/{quest.pk}/turn-in/"' in body
    assert "Turn in as" in body
    # Has the h2 title exactly once
    card = body.split('id="turn-in"')[1]
    assert card.count('<h2 id="turn-in-title" class="h4">Turn in</h2>') == 1
