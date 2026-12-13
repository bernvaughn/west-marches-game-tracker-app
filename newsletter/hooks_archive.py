"""Archive hooks: the Sessions side menu link and the GM session section."""

from django.urls import reverse

from accounts import navigation
from play_sessions import core

from .access import newsletter_available
from .models import NewsletterIssue


def _archive_visible(request):
    """Show the archive link to club members (superusers included) when the
    newsletter feature is on for the club."""
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return False
    if not newsletter_available(getattr(request, "club", None)):
        return False
    return user.is_superuser or getattr(request, "membership", None) is not None


def _section_visible(request, session):
    """Show the Newsletter section to GMs only, on non-cancelled sessions,
    when the newsletter feature is on."""
    if session.cancelled:
        return False
    if not newsletter_available(request.club):
        return False
    return core.can_manage_sessions(request.user, request.club)


def _section_context(request, session):
    """Editor links plus this session's published issues, newest first."""
    club = request.club
    issues = list(
        NewsletterIssue.objects.for_club(club)
        .filter(session=session, status=NewsletterIssue.Status.PUBLISHED)
        .order_by("-published_at", "-pk")
    )
    for issue in issues:
        session_title = ""
        if issue.frozen:
            session_title = issue.frozen.get("session", {}).get("title", "") or ""
        issue.display_title = session_title or issue.session.title
    return {
        "pre_edit_url": reverse(
            "newsletter:pre_edit", kwargs={"club_slug": club.slug, "session_pk": session.pk}
        ),
        "post_edit_url": reverse(
            "newsletter:post_edit", kwargs={"club_slug": club.slug, "session_pk": session.pk}
        ),
        "issues": issues,
    }


def register():
    """Register the archive link in the Sessions menu and the GM section on
    session detail. Both stay hidden when the newsletter toggle is off."""
    # Side menu link under Sessions; no shortcut_order keeps it off the top bar.
    navigation.register(
        "sessions",
        "Newsletter",
        "newsletter:archive",
        _archive_visible,
        icon="book",
    )
    core.register_session_section(
        key="newsletter",
        order=85,
        template="newsletter/_session_section.html",
        context_fn=_section_context,
        visible_fn=_section_visible,
    )
