"""stacked_kinds agrees with eligible_bases (U982)."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from items.enchanting import eligible_bases, stacked_kinds
from items.tests.factories import make_enchantment
from items.tests.test_enchanting import _item, _tag

pytestmark = [pytest.mark.story("U982"), pytest.mark.django_db]


def _setup(club):
    a, b, c, d = (_tag(club, n) for n in ["a", "b", "c", "d"])
    specs = [
        ("plain", False, []),
        ("ab", False, [a, b]),
        ("ab stacked", True, [a, b]),
        ("a stacked", True, [a]),
        ("c", False, [c]),
        ("cd stacked", True, [c, d]),
    ]
    for name, stacked, tags in specs:
        _item(club, name, is_stacked=stacked, unit_name="x" if stacked else "").tags.set(tags)
    _item(club, "magic", rarity="rare", is_stacked=True, unit_name="x").tags.set([a])
    _item(club, "bag", is_container=True).tags.set([a])
    return [
        make_enchantment(club, name_pattern="{base} none"),
        make_enchantment(club, name_pattern="{base} all", require_all=[a, b]),
        make_enchantment(club, name_pattern="{base} any", require_any=[a, c]),
        make_enchantment(club, name_pattern="{base} not", require_none=[a]),
        make_enchantment(club, name_pattern="{base} nope", require_all=[a, d]),
        make_enchantment(
            club, name_pattern="{base} mix", require_all=[a], require_any=[b], require_none=[c]
        ),
    ]


def _prefetched(enchantments):
    from items.models import Enchantment

    return list(
        Enchantment.objects.filter(pk__in=[e.pk for e in enchantments]).prefetch_related(
            "require_all", "require_any", "require_none"
        )
    )


def test_matches_eligible_bases(club):
    enchantments = _prefetched(_setup(club))
    kinds = stacked_kinds(club, enchantments)
    for e in enchantments:
        assert kinds[e.pk] == set(eligible_bases(club, e).values_list("is_stacked", flat=True))
    assert any(len(v) == 2 for v in kinds.values())
    assert any(v == set() for v in kinds.values())


def test_other_club_ignored(club, other_club):
    enchantments = _prefetched(_setup(club))
    before = stacked_kinds(club, enchantments)
    _item(other_club, "foreign", is_stacked=True, unit_name="x")
    assert stacked_kinds(club, enchantments) == before


def test_empty_list_runs_no_query(club):
    with CaptureQueriesContext(connection) as ctx:
        assert stacked_kinds(club, []) == {}
    assert len(ctx) == 0
