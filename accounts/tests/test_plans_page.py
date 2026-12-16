import re

import pytest
from django.test import Client
from django.urls import reverse

from config import plans as plan_config


def _main():
    body = Client().get(reverse("plans")).content.decode()
    return body[body.index("<main") : body.index("</main>")]


def _card(main, key):
    m = re.search(rf'<section[^>]*id="plan-card-{key}".*?</section>', main, re.S)
    return m.group(0)


@pytest.mark.story("U384")
@pytest.mark.django_db
def test_three_cards_no_unlimited():
    main = _main()
    for key in ("free", "plus", "max"):
        assert f'id="plan-{key}"' in main
    assert "Unlimited" not in main and "plan-unlimited" not in main


@pytest.mark.story("U384")
@pytest.mark.django_db
def test_numbers_come_from_config(monkeypatch):
    main = _main()
    assert "1,000" in main and "10,000" in main
    limits = {k: dict(v) for k, v in plan_config.LIMITS.items()}
    limits[plan_config.PLUS]["players"] = 12345
    limits[plan_config.MAX]["town"] = None
    monkeypatch.setattr(plan_config, "LIMITS", limits)
    monkeypatch.setattr(plan_config, "PRICES", {**plan_config.PRICES, "plus": "$7 a sentinel"})
    main = _main()
    assert "12,345" in main and "No limit" in main and "$7 a sentinel" in main


@pytest.mark.story("U384")
@pytest.mark.django_db
def test_notes():
    main = _main()
    assert "Prices are tentative and may change." in main
    assert "Clubs are invite only for now." in main
    assert "Town size counts the shops, downtime actions and quests" in main
    assert "storage" not in main.lower()


@pytest.mark.story("U384")
@pytest.mark.django_db
def test_feature_marks(monkeypatch):
    main = _main()
    assert _card(main, "free").count("Not included") == 6
    for key in ("plus", "max"):
        assert _card(main, key).count("Included") == 6
    features = {**plan_config.FEATURES, plan_config.FREE: frozenset({"map"})}
    monkeypatch.setattr(plan_config, "FEATURES", features)
    free = _card(_main(), "free")
    assert free.count(">Included<") + free.count("Included</") >= 1
    assert free.count("Not included") == 5


@pytest.mark.story("U384")
@pytest.mark.django_db
def test_adds_lines_and_max_note():
    main = _main()
    for key in ("free", "plus", "max"):
        assert plan_config.ADDS[key] in _card(main, key)
    note = "These limits are there only to stop abuse."
    assert main.count(note) == 1 and note in _card(main, "max")


@pytest.mark.story("U384")
def test_old_plans_export_removed():
    assert not hasattr(plan_config, "PLANS")
