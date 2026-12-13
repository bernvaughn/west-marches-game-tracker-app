"""Issue and preview views for newsletter issues."""

from datetime import datetime

from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.urls import reverse

from accounts.permissions import admin_or_gm_required, club_member_required
from newsletter.access import can_manage, newsletter_available_decorator
from newsletter.document import build_live, display_document
from newsletter.models import NewsletterIssue


def _issue_date(document):
    """Return the club-local date captured in the document's session block."""
    starts_at = document["session"]["starts_at"]
    return datetime.fromisoformat(starts_at).date()


@club_member_required
@newsletter_available_decorator
def issue(request, pk, club_slug=None):
    """Render a newsletter issue page for club members.

    Draft issues return 404 to non-GMs. A published issue without a frozen
    document returns 404, since the helper would otherwise build live content.
    """
    issue = get_object_or_404(NewsletterIssue.objects.for_club(request.club), pk=pk)

    if issue.status == NewsletterIssue.Status.DRAFT and not can_manage(request.user, request.club):
        raise Http404("Draft issues are not visible to members.")

    document = display_document(issue)
    if issue.status == NewsletterIssue.Status.PUBLISHED and issue.frozen is None:
        raise Http404("This issue has no frozen document.")

    can_manage_flag = can_manage(request.user, request.club)
    edit_url = None
    if issue.status == NewsletterIssue.Status.DRAFT and can_manage_flag:
        name = (
            "newsletter:pre_edit"
            if issue.kind == NewsletterIssue.Kind.PRE
            else "newsletter:post_edit"
        )
        edit_url = reverse(
            name, kwargs={"club_slug": request.club.slug, "session_pk": issue.session_id}
        )

    context = {
        "club": request.club,
        "issue": issue,
        "document": document,
        "issue_date": _issue_date(document),
        "can_manage": can_manage_flag,
        "edit_url": edit_url,
        "is_preview": False,
    }
    return render(request, "newsletter/issue.html", context)


@admin_or_gm_required
@newsletter_available_decorator
def preview(request, pk, club_slug=None):
    """Render the live document for a newsletter issue (GM preview only).

    Always builds live content, even for a published issue. No edit controls
    are shown.
    """
    issue = get_object_or_404(NewsletterIssue.objects.for_club(request.club), pk=pk)
    document = build_live(issue)

    context = {
        "club": request.club,
        "issue": issue,
        "document": document,
        "issue_date": _issue_date(document),
        "can_manage": True,
        "is_preview": True,
    }
    return render(request, "newsletter/issue.html", context)
