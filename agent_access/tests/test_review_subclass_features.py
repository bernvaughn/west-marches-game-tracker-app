"""The review pages group a subclass's features by level and show edition warnings."""

import dataclasses
import re

import pytest
from django.urls import reverse

from accounts.models import Membership
from agent_access import change_kinds
from agent_access.models import ProposedChange
from agent_access.tokens import create_token
from character_options.models import CharacterClass

pytestmark = pytest.mark.django_db

WARNING = "3 characters on 2014 rules picked this."


@pytest.fixture
def admin(se_club, django_user_model):
    user = django_user_model.objects.create_user("review-admin@example.com")
    Membership.objects.create(user=user, club=se_club, is_club_admin=True, is_game_master=True)
    return user


@pytest.fixture
def conn(admin, se_club):
    return create_token(admin, se_club, "Admin agent")[0]


@pytest.fixture
def fighter(se_club):
    return CharacterClass.objects.for_club(se_club).get(name="Fighter")


def make(se_club, conn, kind, payload, parent=None, temp_id=""):
    return ProposedChange.objects.create(
        club=se_club, connection=conn, kind=kind, payload=payload, parent=parent, temp_id=temp_id
    )


def make_bundle(se_club, conn, fighter, count=4):
    bundle = make(se_club, conn, "bundle", {"name": "Fighters"})
    for i in range(1, count + 1):
        ref = f"$sc{i}"
        make(
            se_club,
            conn,
            "subclass_create",
            {
                "class_id": fighter.pk,
                "name": f"Path {i}",
                "edition": "2014",
                "features": [
                    {"name": f"Nested {i}b", "level": 7},
                    {"name": f"Nested {i}a", "level": 3, "sort_order": 2},
                    {"name": f"Nested {i}c", "level": 3, "sort_order": 1},
                ],
            },
            parent=bundle,
            temp_id=ref,
        )
        for n, level in enumerate([15, 3, 10, 7]):
            make(
                se_club,
                conn,
                "option_feature_create",
                {"source_ref": ref, "name": f"Child {i}-{n}", "level": level},
                parent=bundle,
                temp_id=f"$f{i}{n}",
            )
    return bundle


def bundle_html(client, admin, se_club, bundle):
    client.force_login(admin)
    url = reverse("agent_access:bundle_detail", args=[se_club.slug, bundle.pk])
    return client.get(url).content.decode()


def stub_warnings(monkeypatch, key):
    kind = dataclasses.replace(change_kinds.get(key), warnings=lambda c: [WARNING])
    monkeypatch.setitem(change_kinds._KINDS, key, kind)


@pytest.mark.story("A88")
def test_bundle_groups_features_by_subclass_and_level(client, admin, conn, se_club, fighter):
    bundle = make_bundle(se_club, conn, fighter)
    html = bundle_html(client, admin, se_club, bundle)
    assert html.count('class="wm-subclass-group"') == 4
    groups = html.split('class="wm-subclass-group"')[1:]
    for i, group in enumerate(groups, start=1):
        levels = [int(n) for n in re.findall(r'data-level="(\d+)"', group)]
        assert levels == [3, 7, 10, 15]
        assert group.index(f"Nested {i}c") < group.index(f"Nested {i}a")
        assert group.index(f"Nested {i}a") < group.index(f"Child {i}-1")
        assert group.index(f"Child {i}-1") < group.index(f"Nested {i}b")
    assert "Child 1-0" in html


@pytest.mark.story("A88")
def test_edition_pills(client, admin, conn, se_club, fighter):
    bundle = make(se_club, conn, "bundle", {})
    make(
        se_club,
        conn,
        "subclass_create",
        {
            "class_id": fighter.pk,
            "name": "Pilled",
            "edition": "2024",
            "features": [
                {"name": "Own", "level": 3, "edition": "2014"},
                {"name": "Everyone", "level": 3, "edition": ""},
                {"name": "Inherits", "level": 3},
            ],
        },
        parent=bundle,
        temp_id="$s",
    )
    make(
        se_club,
        conn,
        "subclass_create",
        {"class_id": fighter.pk, "name": "NoEdition", "features": [{"name": "Plain", "level": 1}]},
        parent=bundle,
        temp_id="$t",
    )
    html = bundle_html(client, admin, se_club, bundle)
    first, second = html.split('class="wm-subclass-group"')[1:]

    def pill(group, name):
        return re.search(rf"<strong>{name}</strong>[^<]*<span[^>]*>([^<]*)</span>", group).group(1)

    assert pill(first, "Own") == "2014 rules"
    assert pill(first, "Everyone") == "Both editions"
    assert pill(first, "Inherits") == "2024 rules"
    assert pill(second, "NoEdition") == "Both editions"
    assert pill(second, "Plain") == "Both editions"


@pytest.mark.story("A88")
def test_standalone_subclass_change_page_groups_features(client, admin, conn, se_club, fighter):
    change = make(
        se_club,
        conn,
        "subclass_create",
        {
            "class_id": fighter.pk,
            "name": "Solo",
            "edition": "2014",
            "features": [{"name": "Late", "level": 9}, {"name": "Early", "level": 3}],
        },
    )
    client.force_login(admin)
    html = client.get(
        reverse("agent_access:change_detail", args=[se_club.slug, change.pk])
    ).content.decode()
    assert html.count('class="wm-subclass-group"') == 1
    assert re.findall(r'data-level="(\d+)"', html) == ["3", "9"]
    assert "2014 rules" in html
    assert "Fighter" in html


@pytest.mark.story("A89")
def test_warnings_show_on_change_page_and_bundle_card(
    client, admin, conn, se_club, fighter, monkeypatch
):
    bundle = make_bundle(se_club, conn, fighter, count=1)
    sub = make(se_club, conn, "subclass_create", {"class_id": fighter.pk, "name": "Solo"})
    client.force_login(admin)
    page = reverse("agent_access:change_detail", args=[se_club.slug, sub.pk])
    assert "Edition warning" not in client.get(page).content.decode()
    assert "Edition warning" not in bundle_html(client, admin, se_club, bundle)

    stub_warnings(monkeypatch, "subclass_create")
    assert WARNING in client.get(page).content.decode()
    assert WARNING in bundle_html(client, admin, se_club, bundle)


@pytest.mark.story("A88")
def test_bundle_without_these_kinds_is_unchanged(client, admin, conn, se_club):
    bundle = make(se_club, conn, "bundle", {})
    for i in range(2):
        make(
            se_club,
            conn,
            "item_create",
            {"name": f"Thing {i}", "description": "x"},
            parent=bundle,
            temp_id=f"$i{i}",
        )
    html = bundle_html(client, admin, se_club, bundle)
    assert "wm-subclass-group" not in html
    assert "Edition warning" not in html
    assert "Thing 0" in html and "Thing 1" in html
