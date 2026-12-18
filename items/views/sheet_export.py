"""Item catalogue CSV export. Child X1 fills this module."""

from django.http import Http404

from accounts.permissions import club_admin_required


def header_link(request, filters):
    """Return {"url", "label", "icon"?} for the admin header, or None."""
    return None


@club_admin_required
def sheet_export_csv(request, club_slug):
    raise Http404
