"""View for reminder settings (E5)."""

from django.contrib import messages
from django.shortcuts import redirect, render

from accounts.permissions import club_admin_required
from mail.models import WHATS_NEW_MAX_DAYS, WHATS_NEW_MIN_DAYS, ClubMailSettings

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
                },
            )

        # Deduplicate and sort
        settings_obj.reminder_days = sorted(set(valid_days))
        settings_obj.whats_new_days = whats_new
        settings_obj.save(update_fields=["reminder_days", "whats_new_days"])

        if valid_days:
            messages.success(request, "Reminder days saved.")
        else:
            messages.success(request, "Reminder days saved. No reminders will be sent.")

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
        },
    )
