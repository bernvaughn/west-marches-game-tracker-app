"""Publish/correct views for newsletter issues.

These views handle publishing (freezing) and correcting a newsletter issue.
Both require admin_or_gm_required and newsletter_available permissions.
"""

from django.contrib import messages
from django.db import transaction
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect
from django.template import loader
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from accounts.permissions import admin_or_gm_required
from newsletter.access import newsletter_available_decorator
from newsletter.document import display_document, freeze
from newsletter.email import send_newsletter_email
from newsletter.models import NewsletterIssue


@admin_or_gm_required
@newsletter_available_decorator
@require_http_methods(["POST"])
def publish(request, pk, club_slug=None):
    """Publish a newsletter issue (freeze it)."""
    # Get the issue with proper club scoping
    issue = get_object_or_404(
        NewsletterIssue.objects.filter(club__slug__iexact=request.club.slug), pk=pk
    )

    # Check if issue belongs to the current club
    if issue.club.slug != request.club.slug:
        return HttpResponseRedirect(
            reverse("newsletter:issue", kwargs={"club_slug": request.club.slug, "pk": pk})
        )

    # Check if session is cancelled
    from play_sessions.models import PlaySession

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
    issue = get_object_or_404(
        NewsletterIssue.objects.filter(club__slug__iexact=request.club.slug), pk=pk
    )

    if issue.status != NewsletterIssue.Status.PUBLISHED:
        messages.error(request, "Cannot correct a draft issue.")
        return HttpResponseRedirect(
            reverse("newsletter:issue", kwargs={"club_slug": request.club.slug, "pk": pk})
        )

    if request.method == "POST":
        # Lock the issue
        with transaction.atomic():
            issue_locked = NewsletterIssue.objects.select_for_update().get(pk=pk)

            # Get the current frozen document
            document = display_document(issue_locked)

            # Update recap from session recap
            from play_sessions.models import PlaySession

            session = PlaySession.objects.get(pk=issue.session_id)
            document["recap"] = session.recap

            # Handle custom lines (max 20, 300 chars each)
            custom_lines = request.POST.get("custom_lines", "").splitlines()
            # Keep existing custom items
            existing_custom_items = issue_locked.selection.get("custom", [])

            # Check max 20 custom lines total
            new_lines = [ln for ln in custom_lines if ln.strip()]
            if len(existing_custom_items) + len(new_lines) > 20:
                return render_correct_form(
                    request,
                    issue_locked,
                    error="Maximum 20 custom lines allowed",
                )

            # Process new custom lines
            new_custom_items = []
            for line in custom_lines:
                if line.strip():
                    # Validate length
                    if len(line) > 300:
                        return render_correct_form(
                            request, issue_locked, error="Custom line too long"
                        )
                    # Create new custom item
                    new_custom_items.append(
                        {
                            "id": f"custom:{len(existing_custom_items) + len(new_custom_items)}",
                            "text": line.strip(),
                        }
                    )

            # Combine existing and new custom items
            all_custom_items = list(existing_custom_items) + new_custom_items

            # Update selection
            issue_locked.selection = {
                "dropped": issue_locked.selection.get("dropped", []),
                "custom": all_custom_items,
            }

            # Apply selection to document to add custom items
            from newsletter.document import apply_selection

            document = apply_selection(document, issue_locked.selection)

            # Update frozen document
            issue_locked.frozen = document
            issue_locked.save()
            messages.success(request, "Newsletter issue corrected.")
            return redirect("newsletter:issue", club_slug=request.club.slug, pk=issue_locked.pk)

    # GET request - render form
    return render_correct_form(request, issue)


def render_correct_form(request, issue_locked, error=None):
    """Render the correction form with existing data."""
    # Get the document
    document = display_document(issue_locked)
    recap = document.get("recap", "")
    custom_items = issue_locked.selection.get("custom", [])
    custom_lines_text = "\n".join([item.get("text", "") for item in custom_items])

    template = loader.get_template("newsletter/correct.html")
    context = {
        "issue": issue_locked,
        "recap": recap,
        "custom_items": custom_items,
        "custom_lines": custom_lines_text,
        "error": error,
    }
    return HttpResponse(template.render(context, request))
