"""Admin retire and restore actions for items, tags and enchantments."""

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse

from downtime.models import DowntimeAction
from downtime.tests.factories import make_adventure
from items.models import Enchantment, Item, ItemTag
from items.tests.factories import make_enchantment, make_generated_item, make_item_tag

pytestmark = [pytest.mark.django_db, pytest.mark.story("U213")]


@pytest.fixture
def client(site_admin, login):
    return login(site_admin)


def _gate(club, **gate):
    action = DowntimeAction.objects.create(club=club, name="Gate", cost=1, description="x")
    make_adventure(
        action,
        {
            "text": "Start",
            "choices": [{"label": "G", "gate": gate, "goes_to": {"outcome": {"entries": []}}}],
        },
    )


def _post(client, model, name, action, objs):
    url = reverse(f"admin:items_{name}_changelist")
    resp = client.post(
        url, {"action": action, "_selected_action": [o.pk for o in objs]}, follow=True
    )
    assert resp.status_code == 200
    return [(m.level_tag, str(m)) for m in get_messages(resp.wsgi_request)]


@pytest.mark.parametrize("name", ["item", "itemtag", "enchantment"])
def test_changelist_and_change_form_load(client, club, item, name):
    obj = {
        "item": item,
        "itemtag": make_item_tag(club),
        "enchantment": make_enchantment(club),
    }[name]
    assert client.get(reverse(f"admin:items_{name}_changelist")).status_code == 200
    assert client.get(reverse(f"admin:items_{name}_change", args=[obj.pk])).status_code == 200


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("item", {"convert_selected", "retire_selected", "restore_selected"}),
        ("itemtag", {"retire_selected", "restore_selected"}),
        ("enchantment", {"retire_selected", "restore_selected"}),
    ],
)
def test_actions_listed(client, name, expected):
    resp = client.get(reverse(f"admin:items_{name}_changelist"))
    choices = {c[0] for c in resp.context["action_form"].fields["action"].choices}
    assert expected <= choices


def test_retire_two_items(client, club, item):
    other = Item.objects.create(club=club, name="Lamp", value_cp=5)
    msgs = _post(client, Item, "item", "retire_selected", [item, other])
    assert ("success", "Retired 2.") in msgs
    assert Item.objects.filter(retired=True).count() == 2


def test_retire_skips_gated_item(client, club, item):
    free = Item.objects.create(club=club, name="Lamp", value_cp=5)
    _gate(club, item_id=item.pk)
    msgs = _post(client, Item, "item", "retire_selected", [item, free])
    item.refresh_from_db()
    free.refresh_from_db()
    assert not item.retired
    assert free.retired
    assert any(level == "warning" and "Skipped 1" in text for level, text in msgs)


def test_retire_skips_gated_tag(client, club):
    tag = make_item_tag(club)
    _gate(club, tag=tag)
    _post(client, ItemTag, "itemtag", "retire_selected", [tag])
    tag.refresh_from_db()
    assert not tag.retired


def test_retire_free_tag(client, club):
    tag = make_item_tag(club)
    _post(client, ItemTag, "itemtag", "retire_selected", [tag])
    tag.refresh_from_db()
    assert tag.retired


def test_retire_base_with_gated_generated_item_is_skipped(client, club, item):
    ench = make_enchantment(club)
    gen = make_generated_item(item, ench)
    _gate(club, item_id=gen.pk)
    _post(client, Item, "item", "retire_selected", [item])
    item.refresh_from_db()
    assert not item.retired


def test_retire_base_cascades_to_generated(client, club, item):
    ench = make_enchantment(club)
    gen = make_generated_item(item, ench)
    _post(client, Item, "item", "retire_selected", [item])
    gen.refresh_from_db()
    assert gen.retired


def test_retire_enchantment_cascades_to_generated(client, club, item):
    ench = make_enchantment(club)
    gen = make_generated_item(item, ench)
    _post(client, Enchantment, "enchantment", "retire_selected", [ench])
    gen.refresh_from_db()
    assert gen.retired


def test_retire_generated_item_is_skipped(client, club, item):
    gen = make_generated_item(item, make_enchantment(club))
    _post(client, Item, "item", "retire_selected", [gen])
    gen.refresh_from_db()
    assert not gen.retired


def test_restore_generated_with_retired_enchantment_is_skipped(client, club, item):
    ench = make_enchantment(club)
    gen = make_generated_item(item, ench)
    ench.retired = True
    ench.save(update_fields=["retired"])
    gen.refresh_from_db()
    assert gen.retired
    msgs = _post(client, Item, "item", "restore_selected", [gen])
    gen.refresh_from_db()
    assert gen.retired
    assert any(level == "warning" for level, _ in msgs)


def test_restore_base_restores_generated(client, club, item):
    gen = make_generated_item(item, make_enchantment(club))
    _post(client, Item, "item", "retire_selected", [item])
    gen.refresh_from_db()
    assert gen.retired
    msgs = _post(client, Item, "item", "restore_selected", [item])
    item.refresh_from_db()
    gen.refresh_from_db()
    assert ("success", "Restored 1.") in msgs
    assert not item.retired
    assert not gen.retired


def test_change_form_still_refuses_gated_retire(client, club, item):
    _gate(club, item_id=item.pk)
    url = reverse("admin:items_item_change", args=[item.pk])
    form = client.get(url).context["adminform"].form
    data = {k: (v if v is not None else "") for k, v in form.initial.items()}
    data["retired"] = "on"
    data = {k: v for k, v in data.items() if v is not False}
    resp = client.post(url, data)
    item.refresh_from_db()
    assert not item.retired
    assert resp.status_code == 200
