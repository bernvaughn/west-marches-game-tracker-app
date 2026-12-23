"""Publish/correct views for newsletter issues.

These views handle publishing (freezing) and correcting a newsletter issue.
Both require admin_or_gm_required and newsletter_available permissions.
"""

from django.contrib import messages
from django.db import transaction
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from accounts.permissions import admin_or_gm_required
from newsletter.access import newsletter_available_decorator
from newsletter.document import apply_selection, freeze
from newsletter.email import send_newsletter_email
from newsletter.models import NewsletterIssue
from play_sessions.models import PlaySession, SessionTable


@admin_or_gm_required
@newsletter_available_decorator
@require_http_methods(["POST"])
def publish(request, pk, club_slug=None):
    """Publish a newsletter issue (freeze it)."""
    # Get the issue with proper club scoping
    issue = get_object_or_404(NewsletterIssue.objects.for_club(request.club), pk=pk)

    # Check if session is cancelled
    session = PlaySession.objects.get(pk=issue.session_id)
    if session.cancelled:
        messages.error(request, "Cannot publish a cancelled session.")
        return HttpResponseRedirect(
            reverse("newsletter:issue", kwargs={"club_slug": request.club.slug, "pk": pk})
        )

    # Use transaction to lock the issue and freeze it
    with transaction.atomic():
        # Lock the issue row
        issue_locked = NewsletterIssue.objects.select_for_update().get(pk=pk)

        # Check if already published
        if issue_locked.status == NewsletterIssue.Status.PUBLISHED:
            messages.info(request, "Issue already published.")
            return HttpResponseRedirect(
                reverse("newsletter:issue", kwargs={"club_slug": request.club.slug, "pk": pk})
            )

        # Freeze the issue
        freeze(issue_locked, request.user)

    # Queue email if requested and not already emailed
    email_requested = request.POST.get("email_issue", "off") == "on"
    if email_requested:
        if issue_locked.emailed_at is not None:
            messages.info(request, "Newsletter issue already emailed.")
        else:
            # Queue emails outside transaction (queue_email handles after-commit)
            sent_count = send_newsletter_email(issue_locked)
            if sent_count > 0:
                # Set emailed_at if at least one email was queued
                issue_locked.emailed_at = timezone.now()
                issue_locked.save(update_fields=["emailed_at"])
                messages.success(request, "Newsletter issue published and email queued.")
            else:
                messages.warning(request, "Newsletter issue published but no emails were queued.")
    else:
        messages.success(request, "Newsletter issue published.")

    return redirect("newsletter:issue", club_slug=request.club.slug, pk=issue_locked.pk)


@admin_or_gm_required
@newsletter_available_decorator
@require_http_methods(["GET", "POST"])
def correct(request, pk, club_slug=None):
    """Correct a published newsletter issue."""
    # Get the published issue
    issue = get_object_or_404(NewsletterIssue.objects.for_club(request.club), pk=pk)

    if issue.status != NewsletterIssue.Status.PUBLISHED:
        messages.error(request, "Cannot correct a draft issue.")
        return HttpResponseRedirect(
            reverse("newsletter:issue", kwargs={"club_slug": request.club.slug, "pk": pk})
        )

    if request.method == "GET":
        return render_correct_form(request, issue)

    lines = [
        line.strip() for line in request.POST.get("custom_lines", "").splitlines() if line.strip()
    ]
    if len(lines) > 20:
        return render_correct_form(request, issue, error="Maximum 20 custom lines allowed")
    if any(len(line) > 300 for line in lines):
        return render_correct_form(request, issue, error="Custom line too long")

    with transaction.atomic():
        issue = NewsletterIssue.objects.select_for_update().get(pk=pk)
        document = issue.frozen
        document["sections"] = [sec for sec in document["sections"] if sec["key"] != "gm"]
        requested = set(request.POST.getlist("remove_items"))
        removed = [
            item["key"]
            for sec in document["sections"]
            for item in sec["items"]
            if item["key"] in requested
        ]
        if "recap" in request.POST:
            recap = request.POST["recap"].strip()
            document["recap"] = recap
            if "recaps" in document:
                others = [r for r in document["recaps"] if not r.get("is_default")]
                default = [r for r in document["recaps"] if r.get("is_default")]
                if default and recap:
                    default[0]["text"] = recap
                elif recap:
                    default = [
                        {
                            "table_id": None,
                            "is_default": True,
                            "label": "Club table",
                            "gm_name": "",
                            "text": recap,
                        }
                    ]
                else:
                    default = []
                document["recaps"] = default + others
            if issue.kind == NewsletterIssue.Kind.POST:
                PlaySession.objects.filter(pk=issue.session_id).update(
                    recap=recap, updated=timezone.now()
                )
                SessionTable.objects.filter(session_id=issue.session_id, is_default=True).update(
                    recap=recap
                )

        issue.selection = {
            "dropped": list(dict.fromkeys([*issue.selection.get("dropped", []), *removed])),
            "custom": [{"id": str(index), "text": line} for index, line in enumerate(lines)],
        }
        issue.frozen = apply_selection(document, issue.selection)
        issue.save(update_fields=["selection", "frozen", "updated"])

    messages.success(request, "Newsletter issue corrected.")
    return redirect("newsletter:issue", club_slug=request.club.slug, pk=issue.pk)


def render_correct_form(request, issue, error=None):
    """Show the current recap and the editable parts of the frozen issue."""
    sections = issue.frozen["sections"]
    recap = (
        issue.session.recap if issue.kind == NewsletterIssue.Kind.POST else issue.frozen["recap"]
    )
    custom_lines = "\n".join(entry["text"] for entry in issue.selection.get("custom", []))
    context = {
        "issue": issue,
        "recap": request.POST.get("recap", recap),
        "custom_lines": request.POST.get("custom_lines", custom_lines),
        "removable_sections": [sec for sec in sections if sec["key"] != "gm" and sec["items"]],
        "removed_keys": request.POST.getlist("remove_items"),
        "error": error,
    }
    return render(request, "newsletter/correct.html", context)
