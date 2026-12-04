from datetime import timedelta

import pytest
from django.db import IntegrityError
from django.db.models import F
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from downtime import services
from downtime.forms import DowntimeActionForm
from downtime.models import DowntimeAction, DowntimeEntry, DowntimePointEntry, DowntimeResult
from ledger.models import LedgerEntry
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("A22")]


class FixedRng:
    def __init__(self, index):
        self.index = index

    def choices(self, population, weights=None, k=1):
        return [population[self.index]]


def fund(character, n=5):
    services.award(character, n)


def _make_action(club, *, max_uses=None, period_days=None, cooldown_days=None, cost=1):
    return DowntimeAction.objects.create(
        club=club,
        name="Test action",
        cost=cost,
        max_uses=max_uses,
        period_days=period_days,
        cooldown_days=cooldown_days,
        start_date=timezone.localdate() - timedelta(days=1),
    )


def _make_entries(action):
    return [
        DowntimeEntry.objects.create(action=action, label="Bread", weight=3, coins=10, order=0),
        DowntimeEntry.objects.create(action=action, label="Nothing", weight=1, order=1),
    ]


def url(name, club, *args):
    return reverse(f"downtime:{name}", args=[club.slug, *args])


def test_no_rules_spend_works(character, action, entries, player):
    fund(character)
    res = services.spend(character, action, player, FixedRng(0))
    assert res.entry == entries[0]
    assert services.balance(character) == 4


def test_max_uses_no_period_first_passes_second_blocked(
    character, action, entries, player, other_player, club
):
    action.max_uses = 1
    action.save()
    fund(character)
    services.spend(character, action, player, FixedRng(0))
    with pytest.raises(services.RuleBlocked) as exc:
        services.spend(character, action, player, FixedRng(0))
    assert "Uses limit" in str(exc.value)
    # a second character can still spend
    owner = Membership.objects.get(user=other_player, club=club)
    other_char = Character.objects.create(club=character.club, owner=owner, name="Other")
    fund(other_char, 5)
    services.spend(other_char, action, player, FixedRng(0))
    # points and ledger unchanged after the refusal
    assert DowntimePointEntry.objects.filter(character=character, kind="spend").count() == 1
    assert services.balance(character) == 4
    assert DowntimeResult.objects.filter(character=character, action=action).count() == 1


def test_max_uses_period_two_pass_third_refused(character, action, entries, player):
    action.max_uses = 2
    action.period_days = 7
    action.save()
    fund(character, 5)
    services.spend(character, action, player, FixedRng(0))
    services.spend(character, action, player, FixedRng(0))
    assert DowntimeResult.objects.filter(character=character, action=action).count() == 2
    with pytest.raises(services.RuleBlocked) as exc:
        services.spend(character, action, player, FixedRng(0))
    assert "Uses limit" in str(exc.value)
    assert "every 7 days" in str(exc.value)
    assert "Available again on" in str(exc.value)


def test_max_uses_period_after_window_passes(character, action, entries, player):
    action.max_uses = 2
    action.period_days = 7
    action.save()
    fund(character, 5)
    services.spend(character, action, player, FixedRng(0))
    services.spend(character, action, player, FixedRng(0))
    DowntimeResult.objects.filter(character=character, action=action).update(
        created=F("created") - timedelta(days=7)
    )
    res = services.spend(character, action, player, FixedRng(0))
    assert res is not None


def test_max_uses_period_at_six_days_still_refuses(character, action, entries, player):
    action.max_uses = 2
    action.period_days = 7
    action.save()
    fund(character, 5)
    services.spend(character, action, player, FixedRng(0))
    services.spend(character, action, player, FixedRng(0))
    DowntimeResult.objects.filter(character=character, action=action).update(
        created=F("created") - timedelta(days=6)
    )
    with pytest.raises(services.RuleBlocked):
        services.spend(character, action, player, FixedRng(0))


def test_cooldown_refuses_next_day(character, action, entries, player):
    action.cooldown_days = 3
    action.save()
    fund(character)
    services.spend(character, action, player, FixedRng(0))
    tomorrow = timezone.localdate() + timedelta(days=1)
    with pytest.raises(services.RuleBlocked) as exc:
        services.spend(character, action, player, FixedRng(0), today=tomorrow)
    assert "Cooldown" in str(exc.value)
    assert "wait until" in str(exc.value)


def test_cooldown_passes_after_three_days(character, action, entries, player):
    action.cooldown_days = 3
    action.save()
    fund(character, 5)
    services.spend(character, action, player, FixedRng(0))
    three_days_later = timezone.localdate() + timedelta(days=3)
    res = services.spend(character, action, player, FixedRng(0), today=three_days_later)
    assert res is not None


def test_refusal_leaves_counts_unchanged(character, action, entries, player):
    action.max_uses = 1
    action.save()
    fund(character)
    services.spend(character, action, player, FixedRng(0))
    before_balance = services.balance(character)
    before_entries = DowntimePointEntry.objects.count()
    before_results = DowntimeResult.objects.count()
    before_ledger = LedgerEntry.objects.count()
    with pytest.raises(services.RuleBlocked):
        services.spend(character, action, player, FixedRng(0))
    assert services.balance(character) == before_balance
    assert DowntimePointEntry.objects.count() == before_entries
    assert DowntimeResult.objects.count() == before_results
    assert LedgerEntry.objects.count() == before_ledger


def test_dead_character_still_cannot_spend(character, action, entries, player):
    action.max_uses = 1
    action.save()
    character.died_on = timezone.localdate()
    character.save(update_fields=["died_on"])
    fund(character)
    with pytest.raises(services.CharacterBlocked):
        services.spend(character, action, player, FixedRng(0))


def test_rule_block_reason_empty_when_no_rules(character, action, player):
    assert services.rule_block_reason(character, action) == ""


def test_rule_block_reason_names_rule(character, action, player):
    action.max_uses = 1
    action.save()
    DowntimeEntry.objects.create(action=action, label="Bread", weight=3, coins=10, order=0)
    fund(character)
    services.spend(character, action, player, FixedRng(0))
    reason = services.rule_block_reason(character, action)
    assert "Uses limit" in reason
    assert action.name in reason


# ---- form ----


def test_form_period_without_max_uses_refused(club):
    form = DowntimeActionForm({"name": "X", "cost": "1", "period_days": "7"}, club=club)
    assert not form.is_valid()
    assert "period_days" in form.errors


def test_form_values_below_1_refused(club):
    form = DowntimeActionForm({"name": "X", "cost": "1", "max_uses": "0"}, club=club)
    assert not form.is_valid()
    assert "max_uses" in form.errors


def test_form_blank_everything_saves(club):
    form = DowntimeActionForm({"name": "X", "cost": "1"}, club=club)
    assert form.is_valid(), form.errors
    action = form.save()
    assert action.max_uses is None
    assert action.period_days is None
    assert action.cooldown_days is None


# ---- db constraint ----


def test_db_constraint_period_without_max_uses(club):
    with pytest.raises(IntegrityError):
        DowntimeAction.objects.create(club=club, name="Bad action", cost=1, period_days=7)


# ---- views ----


def test_play_page_shows_disabled_button_with_rule_text(login, club, player, character, action):
    action.max_uses = 1
    action.save()
    DowntimeEntry.objects.create(action=action, label="Bread", weight=3, coins=10, order=0)
    DowntimeEntry.objects.create(action=action, label="Nothing", weight=1, order=1)
    fund(character)
    services.spend(character, action, player, FixedRng(0))
    body = login(player).get(url("play", club)).content.decode()
    assert "disabled" in body
    assert "Uses limit" in body


def test_spend_post_shows_message_and_writes_nothing(login, club, player, character, action):
    action.max_uses = 1
    action.save()
    DowntimeEntry.objects.create(action=action, label="Bread", weight=3, coins=10, order=0)
    DowntimeEntry.objects.create(action=action, label="Nothing", weight=1, order=1)
    fund(character)
    services.spend(character, action, player, FixedRng(0))
    before = LedgerEntry.objects.count()
    c = login(player)
    r = c.post(url("spend", club, action.pk), follow=True)
    assert "Uses limit" in r.content.decode()
    assert LedgerEntry.objects.count() == before
    assert DowntimeResult.objects.filter(character=character, action=action).count() == 1


# ---- dashboard ----


class _MockRequest:
    def __init__(self, club, user):
        self.club = club
        self.user = user


def _membership(player, club):
    return Membership.objects.get(user=player, club=club)


def test_dashboard_provider_returns_uses_limit_reason(club, player, character, action, entries):
    """DowntimeDashboardProvider marks an action unaffordable with the rule reason."""
    action.max_uses = 1
    action.save()
    fund(character)
    services.spend(character, action, player, FixedRng(0))
    from accounts.dashboard_providers import DowntimeDashboardProvider

    provider = DowntimeDashboardProvider()
    request = _MockRequest(club, player)
    membership = _membership(player, club)
    ctx = provider.get_context(request, club, character, membership)
    act = ctx["actions"][0]
    assert act["affordable"] is False
    assert "Uses limit" in act["reason"]


def test_dashboard_spend_view_refuses_rule_block(login, club, player, character, action, entries):
    """Dashboard spend GET/POST returns 404 and writes no result for a rule-blocked character."""
    action.max_uses = 1
    action.save()
    fund(character)
    services.spend(character, action, player, FixedRng(0))
    c = login(player)
    spend_url = reverse("accounts:dashboard_downtime_spend", args=[club.slug, action.pk])
    before = DowntimeResult.objects.filter(character=character, action=action).count()
    resp = c.get(spend_url, HTTP_HX_REQUEST="true")
    assert resp.status_code == 404
    assert DowntimeResult.objects.filter(character=character, action=action).count() == before
