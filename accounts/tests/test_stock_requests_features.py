"""Cross-feature rule: stock requests wait while shops are off (U234).

No code path deletes or closes a stock request when shops go off. The URL is
already refused by middleware; the inbox shows a waiting badge and the data
survives off and on.
"""

import pytest
from django.urls import reverse

from accounts.models import Message

pytestmark = [pytest.mark.django_db, pytest.mark.story("U234")]


SR = Message.Kind.STOCK_REQUEST


def test_stock_request_kept_and_tagged_while_shops_off(
    club, player, character, club_admin, login, club_features_off
):
    """Create a request, switch shops off and on: URL 404 while off, data unchanged."""
    c = login(player)
    url = reverse("accounts:stock_request_new", args=[club.slug])

    # Request created while shops are on
    r = c.post(url, {"body": "Armor please"})
    assert r.status_code == 302
    msg = Message.objects.get(kind=SR)
    assert msg.body == "Armor please"
    assert msg.status == Message.Status.OPEN

    # Shops off: URL refused, message kept, status unchanged
    club_features_off(club, "shops")
    r = c.get(url)
    assert r.status_code == 404
    msg.refresh_from_db()
    assert msg.body == "Armor please"
    assert msg.status == Message.Status.OPEN

    # Inbox shows the waiting badge (admin views the inbox)
    admin_client = login(club_admin)
    inbox = reverse("accounts:message_inbox", args=[club.slug])
    html = admin_client.get(inbox).content.decode()
    assert "Waiting: shops are off" in html

    # Switch back on: URL works again and data is the same
    from accounts.features import set_feature

    set_feature(club, "shops", True)
    r = c.get(url)
    assert r.status_code == 200
    msg.refresh_from_db()
    assert msg.body == "Armor please"
    assert msg.status == Message.Status.OPEN

    # A new request can be created while shops are on
    r = c.post(url, {"body": "More rope please"})
    assert r.status_code == 302
    assert Message.objects.filter(kind=SR).count() == 2
