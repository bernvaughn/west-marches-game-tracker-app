import pytest
from django.contrib.messages import get_messages
from django.urls import reverse

from player_characters.life import inventory_lock_reason


def _toggle(client, character, on):
    url = reverse("characters:shop_toggle", args=[character.club.slug, character.pk])
    return client.post(url, {"shop_open": "on"} if on else {})


def _sheet(client, character):
    url = reverse("characters:detail", args=[character.club.slug, character.pk])
    return client.get(url, {"tab": "inventory"})


@pytest.fixture
def owner_client(client, player):
    client.force_login(player)
    return client


@pytest.mark.story("U1373")
def test_locked_character_cannot_turn_on_stall(owner_client, locked_character):
    assert inventory_lock_reason(locked_character)
    response = _toggle(owner_client, locked_character, True)
    assert response.status_code == 302
    locked_character.refresh_from_db()
    assert locked_character.shop_open is False
    msgs = list(get_messages(response.wsgi_request))
    assert any(inventory_lock_reason(locked_character) in str(m) for m in msgs)
    assert any("wm-lock-url:" in m.extra_tags for m in msgs)


@pytest.mark.story("U1373")
def test_locked_sheet_shows_disabled_switch_reason_and_link(owner_client, locked_character):
    response = _sheet(owner_client, locked_character)
    html = response.content.decode()
    assert response.context["shop_block_reason"]
    start = html.index('id="shop-open"')
    tag = html[start : html.index(">", start)]
    assert "disabled" in tag
    assert "checked" not in tag
    assert 'id="shop-block-reason"' in html
    assert response.context["shop_block_reason"] in html
    assert f'href="{response.context["lock_url"]}"' in html
    assert "For sale in your stall" not in html


@pytest.mark.story("U1373")
def test_locked_character_can_turn_stall_off(owner_client, locked_character):
    locked_character.shop_open = True
    locked_character.save(update_fields=["shop_open"])
    response = _toggle(owner_client, locked_character, False)
    assert response.status_code == 302
    locked_character.refresh_from_db()
    assert locked_character.shop_open is False
