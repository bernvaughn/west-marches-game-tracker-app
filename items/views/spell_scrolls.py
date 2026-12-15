"""Views for importing spell scrolls (club admin only)."""

from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.permissions import club_admin_required
from accounts.plan_limits import LimitReached
from items.limits import plan_notice
from items.models import ItemTag
from items.spell_scroll_forms import SpellScrollImportForm
from items.spell_scrolls import (
    DEFAULT_PRICES_GP,
    LEVELS,
    SRD_ATTRIBUTION,
    import_spell_scrolls,
    level_label,
)


def _level_rows(form):
    """Build a row per spell level for the import form template."""
    rows = []
    for level in LEVELS:
        rows.append(
            {
                "level": level,
                "label": level_label(level),
                "import_field": form[f"import_{level}"],
                "price_field": form[f"price_{level}"],
            }
        )
    return rows


def _render_form(request, form, status=200):
    club = request.club
    return render(
        request,
        "items/spell_scrolls.html",
        {
            "club": club,
            "form": form,
            "levels": LEVELS,
            "default_prices": DEFAULT_PRICES_GP,
            "level_rows": _level_rows(form),
            "srd_attribution": SRD_ATTRIBUTION,
        },
        status=status,
    )


@club_admin_required
def spell_scrolls(request, club_slug=None):
    """Import spell scrolls for the club.

    GET shows the import form (levels and editable prices, never writes).
    POST imports one tagged scroll item per SRD spell for the chosen levels,
    skipping any scroll that already exists, and never overwriting an
    edited item. Club admin only; GET and POST are both guarded.
    """
    club = request.club
    if request.method == "GET":
        return _render_form(request, SpellScrollImportForm())

    form = SpellScrollImportForm(request.POST)
    if not form.is_valid():
        return _render_form(request, form, status=400)

    levels = form.selected_levels()
    prices_cp = form.prices_cp()
    try:
        added, skipped, skipped_names = import_spell_scrolls(club, levels, prices_cp)
    except LimitReached as exc:
        messages.error(request, plan_notice(exc))
        return _render_form(request, form, status=400)
    if skipped:
        shown = skipped_names[:10]
        more = skipped - 10
        skipped_text = ", ".join(shown)
        if more > 0:
            skipped_text += f" and {more} more"
        messages.warning(
            request,
            f"Added {added} spell scroll{'' if added == 1 else 's'}; "
            f"skipped {skipped}: {skipped_text}.",
        )
    else:
        messages.success(request, f"Added {added} spell scroll{'' if added == 1 else 's'}.")

    tag = ItemTag.objects.filter(club=club, name__iexact="spell scroll").first()
    url = reverse("items:index", args=[club.slug])
    if tag is not None:
        url += f"?tag={tag.pk}"
    return redirect(url)
