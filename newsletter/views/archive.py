"""Archive view: the club's published newsletter issues, members only."""

from django.core.paginator import Paginator
from django.db.models import F
from django.http import Http404
from django.shortcuts import render

from accounts.permissions import club_member_required

from ..access import newsletter_available
from ..models import NewsletterIssue

PAGE_SIZE = 12


@club_member_required
def archive(request, club_slug):
    """List the club's published newsletter issues, newest first.

    Returns 404 when the newsletter feature is off for the club.
    ``?kind=pre`` or ``?kind=post`` filters by issue kind; anything else
    shows all issues.
    """
    if not newsletter_available(request.club):
        raise Http404("Newsletter is not available for this club.")

    kind = request.GET.get("kind", "")
    if kind not in NewsletterIssue.Kind.values:
        kind = ""

    issues = (
        NewsletterIssue.objects.for_club(request.club)
        .filter(status=NewsletterIssue.Status.PUBLISHED)
        .select_related("session")
    )
    if kind:
        issues = issues.filter(kind=kind)

    # Newest published_at first, null timestamps last, descending pk for ties.
    issues = issues.order_by(F("published_at").desc(nulls_last=True), "-pk")

    paginator = Paginator(issues, PAGE_SIZE)
    page_obj = paginator.get_page(request.GET.get("page"))

    context = {
        "club": request.club,
        "page_obj": page_obj,
        "selected_kind": kind,
    }
    return render(request, "newsletter/archive.html", context)
