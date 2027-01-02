"""Item catalogue CSV export."""

from django.urls import reverse

from accounts.permissions import club_admin_required, is_club_admin
from core.csv_cells import csv_response
from items.listing import ItemListFilter
from items.sheet_columns import COLUMNS, export_row
from play_sessions.core import club_today

CHUNK_SIZE = 500


def header_link(request, filters):
    """Return {"url", "label", "icon"?} for the admin header, or None."""
    if not is_club_admin(request.user, request.club):
        return None
    url = reverse("items:sheet_export_csv", args=[request.club.slug]) + filters.querystring()
    return {"url": url, "label": "Download CSV", "icon": "download"}


@club_admin_required
def sheet_export_csv(request, club_slug):
    filters = ItemListFilter.from_request(request, True)
    rows = (export_row(item) for item in filters.items.iterator(chunk_size=CHUNK_SIZE))
    filename = f"items-{request.club.slug}-{club_today(request.club).isoformat()}.csv"
    return csv_response(filename, COLUMNS, rows)
