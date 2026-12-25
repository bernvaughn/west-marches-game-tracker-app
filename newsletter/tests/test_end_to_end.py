"""Exercise the newsletter through the GM and member pages and the mail queue."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from bs4 import BeautifulSoup
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.features import set_feature
from items.models import Item
from items.rarity import Rarity
from ledger.models import LedgerEntry, LedgerLine
from mail.jobs import registered_jobs
from mail.models import EmailMessage, NoticeSent
from mail.sending import send_message
from mail.service import queue_email
from newsletter.core import to_club_local
from newsletter.models import NewsletterIssue
from play_sessions.models import PlaySession
from player_characters.models import Character, CharacterStatusChange

pytestmark = pytest.mark.django_db
STARTUP_JOBS = dict(registered_jobs())


def _submit(client, page, selector, **values):
    form = BeautifulSoup(page.content, "html.parser").select_one(selector)
    fields = {field["name"]: field["value"] for field in form.select('input[type="hidden"]')}
    return client.post(form.get("action") or page.request["PATH_INFO"], fields | values)


def _link(page, label):
    links = BeautifulSoup(page.content, "html.parser").find_all("a", href=True)
    return next(link["href"] for link in links if link.get_text(strip=True) == label)


@pytest.mark.story("U295")
@pytest.mark.story("U302")
@pytest.mark.story("U306")
@pytest.mark.story("U310")
def test_post_issue_lifecycle(nl_club, nl_session, nl_gm, nl_member, settings):
    settings.MAIL_ENABLED = True
    settings.SITE_URL = "https://clubs.example.com"
    gm = Client(enforce_csrf_checks=True)
    gm.force_login(nl_gm.user)
    member = Client()
    member.force_login(nl_member.user)
    club = {"club_slug": nl_club.slug}
    session = {**club, "session_pk": nl_session.pk}

    day = to_club_local(nl_club, nl_session.starts_at).date()
    character = Character.objects.create(club=nl_club, owner=nl_member, name="Marsh Scout")
    CharacterStatusChange.objects.create(
        character=character, kind=CharacterStatusChange.Kind.DIED, date=day, note="Fell at the ford"
    )
    item = Item.objects.create(club=nl_club, name="Moonstone Blade", rarity=Rarity.RARE)
    entry = LedgerEntry.objects.create(
        club=nl_club, date=day, character=character, kind=LedgerEntry.Kind.AWARD
    )
    award = LedgerLine.objects.create(entry=entry, item=item, quantity=1)

    editor = reverse("newsletter:post_edit", kwargs=session)
    page = gm.get(editor)
    assert page.status_code == 200
    issue = NewsletterIssue.objects.get(session=nl_session, kind="post", status="draft")
    for action in ("drop_death", "keep_death", "drop_award", "keep_award", "drop_death"):
        response = _submit(gm, page, f'form:has(input[name="{action}"])')
        assert response.status_code == 302, action
        page = gm.get(response.url)

    original_line = "The party found an old map."
    response = _submit(
        gm, page, "form:has(textarea)", recap="The expedition returned.", custom_lines=original_line
    )
    assert response.status_code == 302
    page = gm.get(editor)
    preview = gm.get(_link(page, "Preview"))
    assert preview.status_code == 200
    assert b"Moonstone Blade" in preview.content
    assert b"Fell at the ford" not in preview.content
    assert original_line.encode() in preview.content

    reader = _link(page, "Review and publish")
    assert reader == response.url
    assert member.get(reader).status_code == 404
    issue_params = {**club, "pk": issue.pk}
    publish = reverse("newsletter:publish", kwargs=issue_params)
    response = _submit(gm, gm.get(reader), f'form[action="{publish}"]', email_issue="on")
    assert response.url == reader

    issue.refresh_from_db()
    assert issue.status == NewsletterIssue.Status.PUBLISHED
    assert issue.published_by == nl_gm.user
    assert issue.published_at and issue.emailed_at
    published = (issue.published_at, issue.published_by_id, issue.emailed_at)
    messages = EmailMessage.objects.filter(club=nl_club, kind="newsletter")
    message_ids = set(messages.values_list("pk", flat=True))
    assert messages.count() == 2
    message = messages.get(to_address=nl_member.user.email)
    assert message.status == EmailMessage.Status.QUEUED
    assert reader in message.payload.text
    assert original_line in message.payload.text
    assert "Fell at the ford" not in message.payload.text

    archive = reverse("newsletter:archive", kwargs=club)
    assert reader in member.get(archive).content.decode()
    assert original_line.encode() in member.get(reader).content

    nl_session.recap = "Recap edited in wrap-up."
    nl_session.save(update_fields=["recap"])
    assert b"The expedition returned." in member.get(reader).content
    correct = reverse("newsletter:correct", kwargs=issue_params)
    award_key = f"award:{award.pk}"
    for attempt in range(2):
        page = gm.get(correct)
        if attempt == 0:
            assert b"Recap edited in wrap-up." in page.content
            assert BeautifulSoup(page.content, "html.parser").select_one(
                f'input[type="checkbox"][name="remove_items"][value="{award_key}"]'
            )
        response = _submit(
            gm,
            page,
            f'form[action="{correct}"]',
            recap="The expedition returned safely.",
            custom_lines="The party found a silver map.",
            remove_items=[award_key],
        )
        assert response.url == reader
    issue.refresh_from_db()
    nl_session.refresh_from_db()
    assert issue.frozen["recap"] == nl_session.recap == "The expedition returned safely."
    assert (issue.published_at, issue.published_by_id, issue.emailed_at) == published
    assert set(messages.values_list("pk", flat=True)) == message_ids
    corrected = member.get(reader)
    assert corrected.content.count(b"The party found a silver map.") == 1
    assert original_line.encode() not in corrected.content
    assert b"Moonstone Blade" not in corrected.content

    pre_editor = reverse("newsletter:pre_edit", kwargs=session)
    assert gm.get(pre_editor).status_code == 200
    draft = NewsletterIssue.objects.get(session=nl_session, kind="pre")
    draft.selection = {"dropped": [], "custom": [{"id": "1", "text": "Bring a lantern"}]}
    draft.save(update_fields=["selection"])
    selection = draft.selection
    frozen = issue.frozen
    home = reverse("club_home", kwargs=club)
    detail = reverse("play_sessions:session_detail", kwargs={**club, "pk": nl_session.pk})
    assert archive in member.get(home, follow=True).content.decode()
    assert pre_editor in gm.get(detail).content.decode()

    queued = [
        message,
        queue_email(
            kind="newsletter_reminder",
            to=nl_gm.user.email,
            club=nl_club,
            subject="Newsletter due",
            text="Publish your newsletter",
        ).message,
    ]
    set_feature(nl_club, "newsletter", False)
    for url in (archive, reader):
        assert b"<strong>Newsletter</strong>" in member.get(url).content
    for url in (preview.request["PATH_INFO"], editor, pre_editor, correct):
        assert gm.get(url).status_code == 404
    for url in (publish, correct):
        assert (
            gm.post(url, {"csrfmiddlewaretoken": gm.cookies["csrftoken"].value}).status_code == 404
        )
    assert archive not in member.get(home, follow=True).content.decode()
    assert pre_editor not in gm.get(detail).content.decode()
    for email in queued:
        result = queue_email(
            kind=email.kind,
            to=email.to_address,
            club=nl_club,
            subject="Off",
            text="Off",
        )
        assert result.message is None
        send_message(email)
        email.refresh_from_db()
        assert email.status == EmailMessage.Status.FAILED
        assert email.last_error == "feature_off: newsletter"

    set_feature(nl_club, "newsletter", True)
    assert reader in member.get(archive).content.decode()
    assert b"The party found a silver map." in member.get(reader).content
    assert archive in member.get(home, follow=True).content.decode()
    assert pre_editor in gm.get(detail).content.decode()
    assert gm.get(pre_editor).status_code == 200
    issue.refresh_from_db()
    draft.refresh_from_db()
    assert issue.frozen == frozen
    assert draft.selection == selection
    assert NewsletterIssue.objects.filter(session=nl_session).count() == 2


@pytest.mark.story("U300")
@pytest.mark.story("U301")
def test_pre_session_editor_navigates_to_preview_and_publish(
    nl_club, nl_session, nl_gm, nl_member, settings
):
    """Test that pre-session editor has Preview and Review and publish links (Gap 2).

    Covers U300 (pre-session editor links) and U301 (end-to-end flow).
    """
    settings.MAIL_ENABLED = True
    settings.SITE_URL = "https://clubs.example.com"

    gm = Client(enforce_csrf_checks=True)
    gm.force_login(nl_gm.user)
    member = Client()
    member.force_login(nl_member.user)
    club = {"club_slug": nl_club.slug}
    session = {**club, "session_pk": nl_session.pk}

    # GM visits session detail page and follows pre editor link
    detail = reverse("play_sessions:session_detail", kwargs={**club, "pk": nl_session.pk})
    page = gm.get(detail)
    assert page.status_code == 200

    # Pre editor link should be present
    pre_editor = reverse("newsletter:pre_edit", kwargs=session)
    assert pre_editor in page.content.decode()

    # GM follows pre editor link
    page = gm.get(pre_editor)
    assert page.status_code == 200

    # Get the pre issue pk
    pre_issue = NewsletterIssue.objects.get(session=nl_session, kind="pre")
    assert pre_issue.status == NewsletterIssue.Status.DRAFT

    # Page should have Preview and Review and publish links
    content = page.content.decode()
    preview_url = reverse("newsletter:preview", kwargs={**club, "pk": pre_issue.pk})
    issue_url = reverse("newsletter:issue", kwargs={**club, "pk": pre_issue.pk})

    assert preview_url in content
    assert issue_url in content
    assert "Preview" in content
    assert "Review and publish" in content

    # GM clicks Preview - should see the preview
    preview = gm.get(preview_url)
    assert preview.status_code == 200

    # GM clicks Review and publish - should see the issue page with Publish form
    issue_page = gm.get(issue_url)
    assert issue_page.status_code == 200
    publish_url = reverse("newsletter:publish", kwargs={**club, "pk": pre_issue.pk})
    assert publish_url in issue_page.content.decode()
    assert "Publish" in issue_page.content.decode()

    # Add a custom line in pre editor using CSRF-aware form submission
    custom_line = "Bring a lantern"
    response = _submit(
        gm,
        page,
        'form:has(textarea[name="custom_text"])',
        action="add_custom",
        custom_text=custom_line,
    )
    assert response.status_code == 302

    # Verify custom line appears in preview
    preview = gm.get(preview_url)
    assert custom_line.encode() in preview.content

    # GM publishes from the issue page using CSRF-aware form submission
    with patch("mail.service.queue_email") as mock_queue:
        mock_queue.return_value = type("obj", (object,), {"status": "queued", "message": None})()
        response = _submit(gm, gm.get(issue_url), f'form[action="{publish_url}"]', email_issue="on")
        assert response.status_code == 302
        assert response.url == issue_url

    # Verify pre issue is published
    pre_issue.refresh_from_db()
    assert pre_issue.status == NewsletterIssue.Status.PUBLISHED
    assert pre_issue.frozen is not None
    gm_section = next(s for s in pre_issue.frozen["sections"] if s["key"] == "gm")
    assert gm_section["items"] == [{"key": "custom:1", "title": "Bring a lantern", "detail": ""}]
    assert pre_issue.published_by == nl_gm.user

    # Member can read the published pre issue
    member_response = member.get(issue_url)
    assert member_response.status_code == 200
    assert custom_line.encode() in member_response.content


@pytest.mark.story("U310")
@pytest.mark.story("U311")
def test_reminder_switches_and_release_cutoff(nl_club, nl_gm, settings, set_release_cutoff):
    settings.MAIL_ENABLED = True
    settings.SITE_URL = "https://clubs.example.com"
    now = timezone.now()
    set_release_cutoff(now - timedelta(days=4))
    old = PlaySession.objects.create(
        club=nl_club, title="Before release", starts_at=now - timedelta(days=5)
    )
    eligible = PlaySession.objects.create(
        club=nl_club, title="After release", starts_at=now - timedelta(days=3)
    )
    earlier = PlaySession.objects.create(
        club=nl_club, title="Long ago", starts_at=now - timedelta(days=40)
    )
    NewsletterIssue.objects.create(
        club=nl_club,
        session=earlier,
        kind=NewsletterIssue.Kind.PRE,
        status=NewsletterIssue.Status.PUBLISHED,
        published_at=now - timedelta(days=41),
    )
    gm = Client()
    gm.force_login(nl_gm.user)
    home = reverse("club_home", args=[nl_club.slug])
    editor = reverse("newsletter:post_edit", args=[nl_club.slug, eligible.pk])
    archive = reverse("newsletter:archive", args=[nl_club.slug])
    reminder = STARTUP_JOBS["send_newsletter_reminders"]

    assert editor in gm.get(home).content.decode()
    for feature in ("newsletter", "sessions"):
        set_feature(nl_club, feature, False)
        assert b"Newsletter due" not in gm.get(home).content
        assert gm.get(archive).status_code == 404
        reminder()
        assert not EmailMessage.objects.filter(kind="newsletter_reminder").exists()
        assert not NoticeSent.objects.filter(kind="newsletter_reminder").exists()
        set_feature(nl_club, feature, True)

    assert editor in gm.get(home).content.decode()
    reminder()
    reminder()
    message = EmailMessage.objects.get(kind="newsletter_reminder")
    assert message.to_address == nl_gm.user.email
    assert editor in message.payload.text
    assert list(
        NoticeSent.objects.filter(kind="newsletter_reminder").values_list("key", flat=True)
    ) == [str(eligible.pk)]

    # With the eligible session gone, the older session still has no dashboard reminder.
    eligible.cancelled = True
    eligible.save(update_fields=["cancelled"])
    assert b"Newsletter due" not in gm.get(home).content
    assert not NewsletterIssue.objects.filter(session=old).exists()


@pytest.mark.browser
@pytest.mark.story("U312")
def test_member_newsletter_keyboard_and_print(
    transactional_db, live_server, nl_club, nl_session, nl_gm, nl_member
):
    from playwright.sync_api import expect, sync_playwright

    from newsletter.access import get_or_create_draft
    from newsletter.document import freeze

    nl_session.title = "A" * 120
    nl_session.save(update_fields=["title"])
    issue, _ = get_or_create_draft(nl_session, "post")
    issue.selection = {"dropped": [], "custom": [{"id": "1", "text": "Bring a lantern."}]}
    freeze(issue, nl_gm.user)

    member = Client()
    member.force_login(nl_member.user)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": 360, "height": 720})
        context.add_cookies(
            [
                {
                    "name": "sessionid",
                    "value": member.cookies["sessionid"].value,
                    "url": live_server.url,
                }
            ]
        )
        page = context.new_page()
        archive = reverse("newsletter:archive", args=[nl_club.slug])
        reader = reverse("newsletter:issue", args=[nl_club.slug, issue.pk])

        page.goto(live_server.url + archive)
        expect(page.get_by_role("heading", name="Newsletter archive", level=1)).to_be_visible()
        expect(page.get_by_role("heading", name="Published issues", level=2)).to_be_visible()
        cards = page.get_by_role("list").and_(page.locator("#issue-cards"))
        expect(cards.get_by_role("listitem")).to_have_count(1)
        assert page.evaluate("document.documentElement.scrollWidth") == 360

        page.get_by_role("link", name="Back to Sessions").focus()
        for label in ("All issues", "Pre-session", "Post-session"):
            page.keyboard.press("Tab")
            expect(page.locator("#archive-filters").get_by_role("link", name=label)).to_be_focused()
        page.keyboard.press("Tab")
        card = cards.get_by_role("link")
        expect(card).to_be_focused()
        expect(cards.locator(":focus-visible")).to_have_count(1)
        page.keyboard.press("Enter")
        page.wait_for_url(live_server.url + reader)

        masthead = page.locator(".newsletter-masthead")
        expect(masthead.get_by_role("heading", level=1)).to_contain_text(nl_session.title)
        custom = page.locator("#section-gm")
        expect(custom.get_by_role("heading", level=2)).to_have_text("From the game master")
        expect(custom.get_by_role("list").get_by_role("listitem")).to_have_text("Bring a lantern.")
        assert page.evaluate("document.documentElement.scrollWidth") == 360

        print_button = page.get_by_role("button", name="Print")
        for _ in range(40):
            page.keyboard.press("Tab")
            if print_button.evaluate("(el) => el === document.activeElement"):
                break
        expect(print_button).to_be_focused()
        expect(page.locator("[data-wm-print]:focus-visible")).to_have_count(1)

        page.emulate_media(media="print")
        expect(print_button).to_be_hidden()
        expect(page.locator(".site-header")).to_be_hidden()
        expect(masthead).to_have_css("background-color", "rgb(255, 255, 255)")
        expect(masthead).to_have_css("color", "rgb(0, 0, 0)")
        expect(masthead).to_have_css("break-inside", "avoid")
        expect(custom).to_have_css("break-inside", "avoid")
        assert page.evaluate("document.documentElement.scrollWidth") == 360
        browser.close()
