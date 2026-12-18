from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from quests.models import Quest, QuestCompletion, QuestRequirement, QuestReward


@pytest.mark.django_db
def test_quest_admin_changelist_and_change(site_admin, login, club):
    client = login(site_admin)
    url = reverse("admin:quests_quest_changelist")
    response = client.get(url)
    assert response.status_code == 200

    quest = Quest.objects.create(club=club, name="Test Quest")
    url = reverse("admin:quests_quest_change", args=[quest.pk])
    response = client.get(url)
    assert response.status_code == 200


@pytest.mark.django_db
def test_quest_requirement_admin_changelist_and_change(site_admin, login, club, item):
    client = login(site_admin)
    url = reverse("admin:quests_questrequirement_changelist")
    response = client.get(url)
    assert response.status_code == 200

    quest = Quest.objects.create(club=club, name="Test Quest")
    req = QuestRequirement.objects.create(quest=quest, item=item, quantity=1)
    url = reverse("admin:quests_questrequirement_change", args=[req.pk])
    response = client.get(url)
    assert response.status_code == 200


@pytest.mark.django_db
def test_quest_reward_admin_changelist_and_change(site_admin, login, club, item):
    client = login(site_admin)
    url = reverse("admin:quests_questreward_changelist")
    response = client.get(url)
    assert response.status_code == 200

    quest = Quest.objects.create(club=club, name="Test Quest")
    reward = QuestReward.objects.create(quest=quest, item=item, quantity=1, coins=100)
    url = reverse("admin:quests_questreward_change", args=[reward.pk])
    response = client.get(url)
    assert response.status_code == 200


@pytest.mark.django_db
def test_quest_completion_admin_changelist_and_change(site_admin, login, club, character, item):
    client = login(site_admin)
    url = reverse("admin:quests_questcompletion_changelist")
    response = client.get(url)
    assert response.status_code == 200

    quest = Quest.objects.create(club=club, name="Test Quest")
    completion = QuestCompletion.objects.create(quest=quest, character=character, date="2024-01-15")
    url = reverse("admin:quests_questcompletion_change", args=[completion.pk])
    response = client.get(url)
    assert response.status_code == 200


@pytest.mark.django_db
def test_manage_list_status_badge_and_phone_row(club, club_admin, character, item, login):
    """Manage quests renders every status as a status_badge and stacks name + badge on phones."""
    client = login(club_admin)
    today = timezone.localdate()
    live_quest = Quest.objects.create(
        club=club, name="Live quest", start_date=today - timedelta(days=3)
    )
    QuestRequirement.objects.create(quest=live_quest, item=item, quantity=1)
    QuestReward.objects.create(quest=live_quest, coins=100)
    QuestCompletion.objects.create(quest=live_quest, character=character, date=today)
    Quest.objects.create(
        club=club,
        name="Ended quest",
        start_date=today - timedelta(days=20),
        end_date=today - timedelta(days=5),
    )
    upcoming = Quest.objects.create(
        club=club, name="Upcoming quest", start_date=today + timedelta(days=5)
    )
    QuestRequirement.objects.create(quest=upcoming, item=item, quantity=1)
    QuestReward.objects.create(quest=upcoming, coins=100)
    url = reverse("quests:manage", args=[club.slug])
    resp = client.get(url)
    assert resp.status_code == 200
    html = resp.content.decode()
    # Every status renders as a status_badge with the right tone and capitalised text.
    assert '<span class="wm-badge wm-badge--success">Live</span>' in html
    assert '<span class="wm-badge wm-badge--info">Upcoming</span>' in html
    assert '<span class="wm-badge wm-badge--neutral">Ended</span>' in html
    # Never a plain lower-case status cell.
    assert ">live<" not in html
    # Phone summary cell holds the quest name and its badge.
    assert '<td class="d-sm-none wm-req-summary">' in html
    assert "Live quest" in html
    # Start, End and Status are low-value columns hidden below 576 px.
    assert '<th class="wm-date wm-col-optional">Start</th>' in html
    assert '<th class="wm-date wm-col-optional">End</th>' in html
    assert '<th class="wm-col-optional">Status</th>' in html
    # Empty dates use the muted em dash, never a bare "-".
    assert '<span class="text-muted">&mdash;</span>' in html
    assert ">-<" not in html
    # Action buttons keep their names and tooltips.
    assert 'aria-label="Edit quest"' in html
    assert 'aria-label="Delete quest"' in html
    # A quest with a completion shows no delete button: only Ended and Upcoming keep one.
    assert html.count('aria-label="Delete quest"') == 2


@pytest.mark.django_db
@pytest.mark.story("U639")
def test_new_quest_form_has_back_link(club, club_admin, login):
    html = login(club_admin).get(reverse("quests:create", args=[club.slug])).content.decode()
    assert "wm-back-link" in html
    assert "Back to quests" in html
