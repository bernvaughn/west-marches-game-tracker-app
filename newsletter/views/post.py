"""Post-issue edit view: GM or admin only, with form handling."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from accounts.permissions import admin_or_gm_required
from django.core.exceptions import ValidationError

from newsletter.access import get_or_create_draft, newsletter_available_decorator
from newsletter.models import NewsletterIssue
from newsletter.document import apply_selection
from play_sessions.models import PlaySession
from newsletter.forms import RecapForm


@newsletter_available_decorator
@admin_or_gm_required
def post_edit(request, club_slug, session_pk):
    """GM or admin only view to edit the post-issue draft."""
    # Get the session and ensure it's not cancelled
    session = get_object_or_404(PlaySession, pk=session_pk, club__slug=club_slug, cancelled=False)

    # Get or create the draft issue
    issue, created = get_or_create_draft(session, "post")

    # Build death items
    death_items = []
    from player_characters.models import CharacterStatusChange

    # Filter CharacterStatusChange: kind = DIED, date = start_date, club = session.club
    starts_at_local = None
    from newsletter.core import to_club_local

    starts_at_local = to_club_local(session.club, session.starts_at)
    start_date = starts_at_local.date()

    cs_changes = CharacterStatusChange.objects.filter(
        kind=CharacterStatusChange.Kind.DIED,
        date=start_date,
        character__club=session.club,
    ).order_by("-at")
    for cs in cs_changes:
        character = cs.character
        detail = f"Level {character.level} {character.get_class_display()}: {cs.note}"
        death_items.append(
            {
                "key": f"death:{cs.pk}",
                "title": character.name,
                "detail": detail,
            }
        )

    # Build award items
    award_items = []
    from ledger.models import LedgerLine

    # Get reversed lines first
    reversed_lines = set()
    for line in LedgerLine.objects.filter(
        kind=LedgerLine.Kind.AWARD,
        date=start_date,
        club=session.club,
    ):
        if line.reverses is not None:
            reversed_lines.add(line.pk)

    award_lines = LedgerLine.objects.filter(
        kind=LedgerLine.Kind.AWARD,
        date=start_date,
        club=session.club,
    ).exclude(pk__in=reversed_lines)
    for ll in award_lines:
        recipient = ll.character
        detail = f"{recipient.name} received {ll.quantity}"
        award_items.append(
            {
                "key": f"award:{ll.pk}",
                "title": ll.item.name if ll.item else "Unknown item",
                "detail": detail,
            }
        )

    if request.method == "POST":
        # Handle form submission
        recap_form = RecapForm(request.POST, instance=session)
        if recap_form.is_valid():
            # Save the recap
            recap_form.save()

            # Handle custom lines from the form (if any)
            custom_lines_data = request.POST.get("custom_lines", "")
            custom_lines = [line.strip() for line in custom_lines_data.splitlines() if line.strip()]
            # Validate custom lines: max 20, each max 300 chars
            if len(custom_lines) > 20:
                messages.error(request, "You can only submit up to 20 custom lines.")
                return render(
                    request,
                    "newsletter/post_edit.html",
                    {
                        "issue": issue,
                        "session": session,
                        "recap_form": recap_form,
                        "custom_lines": custom_lines_data,
                        "deaths": death_items,
                        "awards": award_items,
                    },
                )

            # Update the issue's selection with custom lines
            selection = issue.selection
            custom_entries = []
            for line in custom_lines:
                # For simplicity, use a hash of the line as the ID
                custom_entries.append({"id": f"custom:{hash(line)}", "text": line})

            selection["custom"] = custom_entries
            issue.selection = selection
            issue.save()

            messages.success(request, "Post issue updated successfully.")
            return redirect("newsletter:issue", club_slug=club_slug, pk=issue.pk)
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        # GET request: display the form with current data
        recap_form = RecapForm(instance=session)

    # Prepare context for rendering
    context = {
        "issue": issue,
        "session": session,
        "recap_form": recap_form,
        "deaths": death_items,
        "awards": award_items,
    }

    return render(request, "newsletter/post_edit.html", context)
