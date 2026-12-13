"""Post-issue edit view: GM or admin only, with form handling."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from accounts.permissions import admin_or_gm_required
from newsletter.access import get_or_create_draft, newsletter_available_decorator
from newsletter.forms import RecapForm
from play_sessions.models import PlaySession


@newsletter_available_decorator
@admin_or_gm_required
def post_edit(request, club_slug, session_pk):
    """GM or admin only view to edit the post-issue draft."""
    # Get the session and ensure it's not cancelled
    session = get_object_or_404(PlaySession, pk=session_pk, club__slug=club_slug, cancelled=False)

    # Get or create the draft issue
    issue, created = get_or_create_draft(session, "post")

    # Build death items
    from newsletter.core import to_club_local
    from player_characters.models import CharacterStatusChange

    starts_at_local = to_club_local(session.club, session.starts_at)
    start_date = starts_at_local.date()

    cs_changes = CharacterStatusChange.objects.filter(
        kind=CharacterStatusChange.Kind.DIED,
        date=start_date,
        character__club=session.club,
    ).order_by("-at")
    death_items = []
    for cs in cs_changes:
        character = cs.character
        char_class = character.char_class or "Unknown"
        detail = f"Level {character.level} {char_class}: {cs.note}"
        death_items.append(
            {
                "key": f"death:{cs.pk}",
                "title": character.name,
                "detail": detail,
            }
        )

    # Build award items
    from ledger.models import LedgerEntry, LedgerLine

    # Get reversed lines first (entries where reverses is not null)
    reversed_line_pks = set(
        LedgerLine.objects.filter(
            entry__kind=LedgerEntry.Kind.AWARD,
            entry__date=start_date,
            entry__club=session.club,
            entry__reverses__isnull=False,
        ).values_list("pk", flat=True)
    )

    award_lines = LedgerLine.objects.filter(
        entry__kind=LedgerEntry.Kind.AWARD,
        entry__date=start_date,
        entry__club=session.club,
    ).exclude(pk__in=reversed_line_pks)

    award_items = []
    for ll in award_lines:
        recipient = ll.character
        if ll.item:
            detail = f"{recipient.name} received {ll.quantity} {ll.item.name}"
            title = ll.item.name
        else:
            detail = f"{recipient.name} received {ll.quantity}"
            title = "Unknown item"
        award_items.append(
            {
                "key": f"award:{ll.pk}",
                "title": title,
                "detail": detail,
            }
        )

    if request.method == "POST":
        # Handle drop actions first
        if "drop_death" in request.POST:
            drop_key = request.POST["drop_death"]
            if drop_key.startswith("death:"):
                selection = issue.selection
                if drop_key not in selection["dropped"]:
                    selection["dropped"].append(drop_key)
                    issue.selection = selection
                    issue.save()
                messages.success(request, "Death entry dropped.")
                return redirect("newsletter:post_edit", club_slug=club_slug, session_pk=session_pk)

        if "drop_award" in request.POST:
            drop_key = request.POST["drop_award"]
            if drop_key.startswith("award:"):
                selection = issue.selection
                if drop_key not in selection["dropped"]:
                    selection["dropped"].append(drop_key)
                    issue.save()
                messages.success(request, "Award entry dropped.")
                return redirect("newsletter:post_edit", club_slug=club_slug, session_pk=session_pk)

        # Handle form submission (recap and custom lines)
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
            else:
                for line in custom_lines:
                    if len(line) > 300:
                        messages.error(request, "Each custom line must be 300 characters or less.")
                        break
                else:
                    # Update the issue's selection with custom lines
                    selection = issue.selection
                    custom_entries = []
                    for line in custom_lines:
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
        "club_slug": club_slug,
        "recap_form": recap_form,
        "deaths": death_items,
        "awards": award_items,
    }

    return render(request, "newsletter/post_edit.html", context)
