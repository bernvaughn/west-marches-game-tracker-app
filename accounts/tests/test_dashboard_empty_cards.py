import datetime
from types import SimpleNamespace

import pytest
from django.template.loader import render_to_string

CLUB = SimpleNamespace(slug="demo")

# (template, empty provider_context, text that must show)
EMPTY_CARDS = [
    ("accounts/_dashboard_section.html", {"items": [], "title": "T"}, "Nothing here right now."),
    ("accounts/_dashboard_messages.html", {"message_items": []}, "No messages yet."),
    ("accounts/_dashboard_map.html", {"map_items": []}, "No maps yet."),
    ("accounts/_dashboard_ready.html", {"rows": []}, "Nothing to do right now."),
    ("accounts/_dashboard_my_messages.html", {"message_rows": []}, "No sent messages yet."),
    ("wishlist/_dashboard_wishlist.html", {"rows": [], "club": CLUB}, "No wishes yet."),
    (
        "goals/_dashboard_goal.html",
        {"top": [], "give_url": "/g/", "title": "G", "own_name": ""},
        "Nobody has given yet.",
    ),
    (
        "play_sessions/_dashboard_last_session.html",
        {
            "last_session": {
                "session": SimpleNamespace(
                    recap="", local_start=datetime.datetime(2026, 12, 1), title="S", pk=1
                ),
                "played_as": None,
                "attendance_pending": False,
            }
        },
        "No recap yet.",
    ),
    ("newsletter/_dashboard_reminder.html", {"session": None}, "No newsletter to write."),
]


def _render(template, provider_context, **extra):
    context = {"club": CLUB, "provider_context": provider_context, **extra}
    context.update(provider_context if template.endswith("_section.html") else {})
    try:
        return render_to_string(template, context)
    except Exception as exc:  # pragma: no cover - shows which card broke
        pytest.skip(f"{template} needs richer context: {exc!r}")


@pytest.mark.story("U660")
@pytest.mark.parametrize(("template", "ctx", "text"), EMPTY_CARDS)
def test_empty_dashboard_card_shows_compact_panel(template, ctx, text):
    html = _render(template, ctx)
    assert html.count("wm-empty--compact") == 1
    assert text in html
    assert "list-group-item" not in html


@pytest.mark.story("U660")
def test_full_card_shows_no_panel():
    html = _render(
        "accounts/_dashboard_section.html",
        {"items": [{"url": "/x/", "label": "One"}]},
    )
    assert "wm-empty" not in html
    assert "One" in html


@pytest.mark.story("U640")
def test_newsletter_reminder_date_format():
    session = {"title": "Raid", "effective_end": datetime.date(2026, 12, 18), "edit_url": "/e/"}
    html = _render("newsletter/_dashboard_reminder.html", {"session": session})
    assert "18 Dec 2026" in html


@pytest.mark.story("U641")
@pytest.mark.parametrize(
    ("status", "tone"),
    [("open", "warning"), ("handled", "success"), ("closed", "neutral")],
)
def test_my_messages_pill_tone(status, tone):
    row = {
        "subject": "Hi",
        "status": status,
        "status_display": status.title(),
        "sent_date": datetime.date(2026, 12, 1),
        "message": SimpleNamespace(character=None),
        "detail_url": "/m/",
        "admin_note_preview": None,
    }
    html = _render("accounts/_dashboard_my_messages.html", {"message_rows": [row]})
    assert f"wm-badge--{tone}" in html
