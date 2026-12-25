"""View for reminder settings (E5)."""

from django.contrib import messages
from django.shortcuts import redirect, render
from django.utils import timezone

from accounts.names import person_name
from accounts.permissions import club_admin_required
from mail.models import WHATS_NEW_MAX_DAYS, WHATS_NEW_MIN_DAYS, ClubMailSettings
from mail.reminders import reminder_recipients
from play_sessions.core import to_club_local
from play_sessions.models import PlaySession

ALLOWED_DAYS = [1, 2, 3, 5, 7]
WHATS_NEW_ERROR = (
    f"Enter a whole number of days from {WHATS_NEW_MIN_DAYS} to {WHATS_NEW_MAX_DAYS}, "
    "or leave it empty."
)


def _parse_whats_new(raw):
    """Return (value, ok). Empty means off (None)."""
    if not raw:
        return None, True
    if not raw.isascii() or not raw.isdigit():
        return None, False
    value = int(raw)
    if WHATS_NEW_MIN_DAYS <= value <= WHATS_NEW_MAX_DAYS:
        return value, True
    return None, False


SKIP_LABELS = [
    ("said_yes", "answered Yes"),
    ("said_no", "answered No"),
    ("no_character", "have no living character"),
    ("opted_out", "turned reminders off"),
    ("suppressed", "have an address that cannot get email"),
]


def _next_reminder(club, settings_obj):
    """Return the preview of the next session reminder, from the saved settings."""
    days = sorted(settings_obj.reminder_days or [])
    if not days:
        return {"state": "off"}
    session = (
        PlaySession.objects.filter(club=club, cancelled=False, starts_at__gt=timezone.now())
        .order_by("starts_at")
        .first()
    )
    if session is None:
        return {"state": "none"}
    rows = reminder_recipients(club, session)
    groups = []
    for variant, title in (
        ("ask", 'Asked "Will you come?"'),
        ("host", "Table hosts"),
        ("note", "Short see-you note"),
    ):
        names = sorted(
            person_name(r.membership.user) for r in rows if r.send and r.variant == variant
        )
        if names:
            groups.append({"title": title, "names": names})
    skipped = []
    for reason, label in SKIP_LABELS:
        count = sum(1 for r in rows if not r.send and r.reason == reason)
        if count:
            skipped.append(f"{count} {label}")
    return {
        "state": "ready",
        "session": session,
        "when": to_club_local(club, session.starts_at),
        "days": days,
        "total": sum(1 for r in rows if r.send),
        "groups": groups,
        "skipped": skipped,
    }


@club_admin_required
def reminder_settings(request, club_slug):
    """Allow club admins to configure reminder days."""
    club = request.club
    settings_obj, _ = ClubMailSettings.objects.get_or_create(club=club)

    if request.method == "POST":
        selected = request.POST.getlist("reminder_days")
        valid_days = []
        for day_str in selected:
            try:
                day = int(day_str)
                if day in ALLOWED_DAYS:
                    valid_days.append(day)
            except ValueError:
                pass

        raw_whats_new = request.POST.get("whats_new_days", "").strip()
        whats_new, ok = _parse_whats_new(raw_whats_new)
        if not ok:
            return render(
                request,
                "mail/reminder_settings.html",
                {
                    "club": club,
                    "allowed_days": ALLOWED_DAYS,
                    "current_days": sorted(set(valid_days)),
                    "whats_new_value": raw_whats_new,
                    "whats_new_error": WHATS_NEW_ERROR,
                    "yes_note": request.POST.get("yes_note") == "on",
                    "next_reminder": _next_reminder(club, settings_obj),
                },
            )

        # Deduplicate and sort
        settings_obj.reminder_days = sorted(set(valid_days))
        settings_obj.whats_new_days = whats_new
        settings_obj.yes_note = request.POST.get("yes_note") == "on"
        settings_obj.save(update_fields=["reminder_days", "whats_new_days", "yes_note"])

        if valid_days:
            messages.success(request, "Settings saved.")
        else:
            messages.success(request, "Settings saved. No reminders will be sent.")

        return redirect("mail:reminder_settings", club_slug=club.slug)

    current_days = settings_obj.reminder_days or [3]
    return render(
        request,
        "mail/reminder_settings.html",
        {
            "club": club,
            "allowed_days": ALLOWED_DAYS,
            "current_days": current_days,
            "whats_new_value": settings_obj.whats_new_days or "",
            "yes_note": settings_obj.yes_note,
            "next_reminder": _next_reminder(club, settings_obj),
        },
    )
