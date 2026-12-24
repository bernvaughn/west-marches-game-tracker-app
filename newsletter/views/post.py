"""Post-issue edit view: GM or admin only, with form handling."""

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from accounts.permissions import admin_or_gm_required
from newsletter import post_content
from newsletter.access import get_or_create_draft, newsletter_available_decorator
from newsletter.models import NewsletterIssue
from play_sessions.models import PlaySession, SessionTable
from play_sessions.recap_forms import RecapForm
from play_sessions.tables import table_link, table_recaps


@newsletter_available_decorator
@admin_or_gm_required
def post_edit(request, club_slug, session_pk):
    """GM or admin only view to edit the post-issue draft."""
    # Get the session and ensure it's not cancelled
    session = get_object_or_404(PlaySession, pk=session_pk, club__slug=club_slug, cancelled=False)

    # Get or create the draft issue
    issue, created = get_or_create_draft(session, "post")

    # Redirect published issues to the correction view
    if issue.status == NewsletterIssue.Status.PUBLISHED:
        return redirect("newsletter:correct", club_slug=club_slug, pk=issue.pk)

    # Build death items
    from django.db.models import Prefetch

    from newsletter.core import to_club_local
    from player_characters.classes import prefetch_classes
    from player_characters.models import Character, CharacterStatusChange

    starts_at_local = to_club_local(session.club, session.starts_at)
    start_date = starts_at_local.date()

    cs_changes = (
        CharacterStatusChange.objects.filter(
            kind=CharacterStatusChange.Kind.DIED,
            date=start_date,
            character__club=session.club,
        )
        .order_by("-at")
        .prefetch_related(Prefetch("character", queryset=prefetch_classes(Character.objects.all())))
    )
    death_items = []
    for cs in cs_changes:
        character = cs.character
        char_class = character.class_summary or "Unknown"
        detail = f"Level {character.level} {char_class}: {cs.note}"
        death_items.append(
            {
                "key": f"death:{cs.pk}",
                "title": character.name,
                "detail": detail,
            }
        )

    # Build award items (filter by rarity: RARE, VERY_RARE, LEGENDARY)
    # Exclude awards that have been reversed (entry has reversals)
    from items.rarity import Rarity
    from ledger.models import LedgerEntry, LedgerLine

    # Get PKs of entries that have been reversed (i.e., have reversals)
    reversed_entry_pks = set(
        LedgerEntry.objects.filter(
            kind=LedgerEntry.Kind.AWARD,
            date=start_date,
            club=session.club,
            reversals__isnull=False,
        ).values_list("pk", flat=True)
    )

    award_lines = (
        LedgerLine.objects.filter(
            entry__kind=LedgerEntry.Kind.AWARD,
            entry__date=start_date,
            entry__club=session.club,
        )
        .exclude(entry__pk__in=reversed_entry_pks)
        .filter(item__rarity__in=[Rarity.RARE, Rarity.VERY_RARE, Rarity.LEGENDARY])
        .select_related("entry__character", "item")
    )

    award_items = []
    for ll in award_lines:
        recipient = ll.entry.character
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

    achievement_items = [
        dict(it) for it in post_content.achievement_items(session.club, start_date)
    ]

    # Get dropped keys for "Keep" buttons
    dropped_keys = set(issue.selection.get("dropped", []))

    if request.method == "POST":
        with transaction.atomic():
            # Re-fetch the issue under lock and recheck status
            locked = NewsletterIssue.objects.select_for_update().get(pk=issue.pk)
            if locked.status == NewsletterIssue.Status.PUBLISHED:
                messages.error(
                    request, "Published issues cannot be edited here. Use the correction view."
                )
                return redirect("newsletter:correct", club_slug=club_slug, pk=locked.pk)

            # Handle drop actions first
            if "drop_death" in request.POST:
                drop_key = request.POST["drop_death"]
                if drop_key.startswith("death:"):
                    selection = dict(locked.selection or {})
                    if drop_key not in selection.get("dropped", []):
                        selection.setdefault("dropped", []).append(drop_key)
                        locked.selection = selection
                        locked.save(update_fields=["selection", "updated"])
                    messages.success(request, "Death entry dropped.")
                    return redirect(
                        "newsletter:post_edit", club_slug=club_slug, session_pk=session_pk
                    )

            if "drop_award" in request.POST:
                drop_key = request.POST["drop_award"]
                if drop_key.startswith("award:"):
                    selection = dict(locked.selection or {})
                    if drop_key not in selection.get("dropped", []):
                        selection.setdefault("dropped", []).append(drop_key)
                        locked.selection = selection
                        locked.save(update_fields=["selection", "updated"])
                    messages.success(request, "Award entry dropped.")
                    return redirect(
                        "newsletter:post_edit", club_slug=club_slug, session_pk=session_pk
                    )

            if "drop_achievement" in request.POST:
                drop_key = request.POST["drop_achievement"]
                if drop_key.startswith("achievement:"):
                    selection = dict(locked.selection or {})
                    if drop_key not in selection.get("dropped", []):
                        selection.setdefault("dropped", []).append(drop_key)
                        locked.selection = selection
                        locked.save(update_fields=["selection", "updated"])
                    messages.success(request, "Achievement entry dropped.")
                    return redirect(
                        "newsletter:post_edit", club_slug=club_slug, session_pk=session_pk
                    )

            # Handle keep (restore) actions
            if "keep_death" in request.POST:
                keep_key = request.POST["keep_death"]
                if keep_key.startswith("death:"):
                    selection = dict(locked.selection or {})
                    if keep_key in selection.get("dropped", []):
                        selection["dropped"].remove(keep_key)
                        locked.selection = selection
                        locked.save(update_fields=["selection", "updated"])
                    messages.success(request, "Death entry restored.")
                    return redirect(
                        "newsletter:post_edit", club_slug=club_slug, session_pk=session_pk
                    )

            if "keep_award" in request.POST:
                keep_key = request.POST["keep_award"]
                if keep_key.startswith("award:"):
                    selection = dict(locked.selection or {})
                    if keep_key in selection.get("dropped", []):
                        selection["dropped"].remove(keep_key)
                        locked.selection = selection
                        locked.save(update_fields=["selection", "updated"])
                    messages.success(request, "Award entry restored.")
                    return redirect(
                        "newsletter:post_edit", club_slug=club_slug, session_pk=session_pk
                    )

            if "keep_achievement" in request.POST:
                keep_key = request.POST["keep_achievement"]
                if keep_key.startswith("achievement:"):
                    selection = dict(locked.selection or {})
                    if keep_key in selection.get("dropped", []):
                        selection["dropped"].remove(keep_key)
                        locked.selection = selection
                        locked.save(update_fields=["selection", "updated"])
                    messages.success(request, "Achievement entry restored.")
                    return redirect(
                        "newsletter:post_edit", club_slug=club_slug, session_pk=session_pk
                    )

            # Handle form submission (recap and custom lines)
            recap_form = RecapForm(request.POST, instance=session)
            if recap_form.is_valid():
                # Save the recap
                recap_form.save()

                # Handle custom lines from the form (if any)
                custom_lines_data = request.POST.get("custom_lines", "")
                custom_lines = [
                    line.strip() for line in custom_lines_data.splitlines() if line.strip()
                ]
                # Validate custom lines: max 20, each max 300 chars
                if len(custom_lines) > 20:
                    messages.error(request, "You can only submit up to 20 custom lines.")
                else:
                    for line in custom_lines:
                        if len(line) > 300:
                            messages.error(
                                request, "Each custom line must be 300 characters or less."
                            )
                            break
                    else:
                        # Update the issue's selection with custom lines
                        selection = dict(locked.selection or {})
                        custom_entries = []
                        # Use stable IDs based on line content hash
                        for line in custom_lines:
                            import hashlib

                            stable_id = hashlib.sha256(line.encode()).hexdigest()[:12]
                            custom_entries.append({"id": f"custom:{stable_id}", "text": line})

                        selection["custom"] = custom_entries
                        locked.selection = selection
                        locked.save(update_fields=["selection", "updated"])
                        messages.success(request, "Post issue updated successfully.")
                        return redirect("newsletter:issue", club_slug=club_slug, pk=locked.pk)
            else:
                messages.error(request, "Please correct the errors below.")
    else:
        # GET request: display the form with current data
        recap_form = RecapForm(instance=session)

    # Prepare context for rendering - include dropped status for each item
    def _add_dropped_status(items):
        """Add 'is_dropped' flag to each item based on selection."""
        for item in items:
            item["is_dropped"] = item["key"] in dropped_keys
        return items

    context = {
        "issue": issue,
        "session": session,
        "club_slug": club_slug,
        "recap_form": recap_form,
        "table_recaps": [
            {**r, "edit_url": table_link("recap", SessionTable.objects.get(pk=r["table_id"]))}
            for r in table_recaps(session)
            if not r["is_default"]
        ],
        "custom_lines": (
            request.POST.get("custom_lines", "")
            if request.method == "POST"
            else "\n".join(entry["text"] for entry in issue.selection.get("custom", []))
        ),
        "deaths": _add_dropped_status(death_items),
        "awards": _add_dropped_status(award_items),
        "achievements": _add_dropped_status(achievement_items),
    }

    return render(request, "newsletter/post_edit.html", context)
