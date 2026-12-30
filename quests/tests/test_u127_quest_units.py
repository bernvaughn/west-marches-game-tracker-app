"""U127: quest pages use plural unit names in counts."""

import re

import pytest
from django.urls import reverse
from django.utils import timezone

from items.tests.factories import make_parchment
from ledger.services import Line, record
from quests.models import Quest, QuestRequirement, QuestReward

pytestmark = [pytest.mark.story("U127"), pytest.mark.django_db]


def _quest(club, need, reward=None):
    item = make_parchment(club)
    quest = Quest.objects.create(club=club, name="Scribe", start_date=timezone.localdate())
    QuestRequirement.objects.create(quest=quest, item=item, quantity=need)
    if reward:
        QuestReward.objects.create(quest=quest, item=item, quantity=reward)
    return quest, item


def _page(login, player, name, pk=None):
    args = ["club-a"] if pk is None else ["club-a", pk]
    return login(player).get(reverse(name, args=args)).content.decode()


def _cells(html):
    return [
        re.sub(r"\s+", " ", c).strip()
        for c in re.findall(r'<td class="num">(.*?)</td>', html, re.S)
    ]


def test_board_have_line_plural_and_singular(login, player, character, club):
    quest, item = _quest(club, 40)
    record(character, "award", [Line(item=item, quantity=20)], note="x")
    html = _page(login, player, "quests:index")
    assert "20 of 40 sheets" in html


def test_board_have_line_singular(login, player, character, club):
    _quest(club, 1)
    html = _page(login, player, "quests:index")
    assert "0 of 1 sheet" in html
    assert "0 of 1 sheets" not in html


def test_notice_requirement_and_reward_counts(login, player, character, club):
    quest, _ = _quest(club, 5, reward=1)
    html = _page(login, player, "quests:detail", quest.pk)
    assert "5 sheets" in html
    assert re.search(r"\b1 sheet\b(?!s)", html)


def test_notice_reward_plural(login, player, character, club):
    quest, _ = _quest(club, 1, reward=5)
    html = _page(login, player, "quests:detail", quest.pk)
    assert "5 sheets" in html


def test_turn_in_card_cells(login, player, character, club):
    quest, item = _quest(club, 5)
    record(character, "award", [Line(item=item, quantity=1)], note="x")
    html = _page(login, player, "quests:detail", quest.pk)
    assert "5 sheets" in _cells(html)
    assert "1 sheet" in _cells(html)
    assert "(sheet)" in html
    assert "4 sheets" in html
