import pytest
from django.template.loader import render_to_string


@pytest.mark.story("U988")
def test_dashboard_messages_card_names_a_club_admin():
    html = render_to_string(
        "accounts/_dashboard_messages.html",
        {"club": type("C", (), {"slug": "demo"})(), "provider_context": {"message_items": []}},
    )
    assert "Message a club admin when you need help." in html
    assert "the club admin" not in html


@pytest.mark.story("U988")
def test_source_text_names_a_club_admin():
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    expected = {
        "views/inbox.py": ["Message sent. A club admin will read it."],
        "dashboard_providers.py": ["Send a message to a club admin"],
        "templates/accounts/inbox/message_new.html": ["Message a club admin"],
        "templates/accounts/inbox/stock_request_new.html": ["Ask a club admin to make"],
        "templates/accounts/feedback/new.html": ["use Message admins in your club"],
        "templates/accounts/invites/join.html": ["Ask a club admin for a new one."],
    }
    for name, texts in expected.items():
        body = (root / name).read_text()
        for text in texts:
            assert text in body
        assert "the club admin" not in body
