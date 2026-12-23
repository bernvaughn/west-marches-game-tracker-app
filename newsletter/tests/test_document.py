"""Tests for the newsletter document helpers."""

import pytest

from newsletter.document import (
    SCHEMA_VERSION,
    apply_selection,
    display_document,
    empty_document,
    freeze,
    item,
    section,
)
from newsletter.models import NewsletterIssue

pytestmark = [pytest.mark.django_db]


class TestEmptyDocument:
    def test_shape_and_kind(self, nl_draft):
        doc = empty_document(nl_draft, "post")
        assert doc["version"] == SCHEMA_VERSION
        assert doc["kind"] == "post"
        assert doc["recap"] == ""
        assert doc["sections"] == []
        session = doc["session"]
        assert session["id"] == nl_draft.session_id
        assert session["title"] == nl_draft.session.title
        assert session["location"] == nl_draft.session.location
        assert session["notes"] == nl_draft.session.notes
        # ISO club-local time (club is UTC).
        assert session["starts_at"].endswith("+00:00")

    def test_pre_kind(self, nl_session):
        from newsletter.access import get_or_create_draft

        pre_issue, _ = get_or_create_draft(nl_session, "pre")
        doc = empty_document(pre_issue, "pre")
        assert doc["kind"] == "pre"


class TestSectionAndItem:
    def test_section_and_item_shapes(self):
        sec = section("deaths", "The fallen", [item("death:1", "Thorn", "Fell to a troll.")])
        assert sec == {
            "key": "deaths",
            "heading": "The fallen",
            "items": [{"key": "death:1", "title": "Thorn", "detail": "Fell to a troll."}],
        }
        assert item("x", "Title") == {"key": "x", "title": "Title", "detail": ""}


class TestApplySelection:
    def test_drops_keys(self, nl_draft):
        doc = {
            "version": 1,
            "kind": "post",
            "session": {},
            "recap": "",
            "sections": [
                section(
                    "deaths", "The fallen", [item("death:1", "Thorn"), item("death:2", "Moss")]
                ),
                section("awards", "Awards", [item("award:1", "Cloak")]),
            ],
        }
        result = apply_selection(doc, {"dropped": ["death:2"], "custom": []})
        keys = [it["key"] for sec in result["sections"] for it in sec["items"]]
        assert keys == ["death:1", "award:1"]

    def test_adds_custom_section(self, nl_draft):
        doc = {
            "version": 1,
            "kind": "post",
            "session": {},
            "recap": "",
            "sections": [section("deaths", "The fallen", [item("death:1", "Thorn")])],
        }
        result = apply_selection(
            doc, {"dropped": [], "custom": [{"id": "c1", "text": "A custom line."}]}
        )
        gm = [s for s in result["sections"] if s["key"] == "gm"]
        assert len(gm) == 1
        assert gm[0]["heading"] == "From the game master"
        assert gm[0]["items"] == [item("custom:c1", "A custom line.")]


class TestFreeze:
    def test_freeze_sets_fields(self, nl_draft, nl_gm):
        by = nl_gm.user
        freeze(nl_draft, by)
        nl_draft.refresh_from_db()
        assert nl_draft.status == NewsletterIssue.Status.PUBLISHED
        assert nl_draft.published_by_id == by.id
        assert nl_draft.published_at is not None
        assert nl_draft.frozen is not None
        assert nl_draft.frozen["version"] == SCHEMA_VERSION
        assert nl_draft.frozen["kind"] == "post"

    def test_second_freeze_keeps_published_at(self, nl_draft, nl_gm):
        freeze(nl_draft, nl_gm.user)
        first = nl_draft.published_at
        nl_draft.refresh_from_db()
        freeze(nl_draft, nl_gm.user)
        nl_draft.refresh_from_db()
        assert nl_draft.published_at == first

    def test_display_document_frozen_after_publish(self, nl_draft, nl_session, nl_gm):
        freeze(nl_draft, nl_gm.user)
        # Changing the session recap does not change the displayed document.
        nl_session.recap = "New recap."
        nl_session.save()
        doc = display_document(nl_draft)
        assert doc == nl_draft.frozen
        assert doc["recap"] == ""

    def test_display_document_live_when_draft(self, nl_draft):
        doc = display_document(nl_draft)
        assert doc["version"] == SCHEMA_VERSION
        assert doc["kind"] == "post"
        assert doc["recap"] == ""
        # Live document includes deaths and awards sections (may be empty)
        assert "sections" in doc
        # Sections may be present (deaths, awards) but empty if no data
