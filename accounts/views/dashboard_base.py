"""Base class for dashboard HTMX partial endpoints."""

from django.http import Http404
from django.shortcuts import render
from django.views import View

from accounts.htmx import hx_response
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from player_characters.selection import selected_character


class DashboardHTMXView(View):
    """Base class for dashboard HTMX partial endpoints.

    Common pattern: GET returns a modal fragment, POST processes and returns an
    HX-Trigger response. Every endpoint is wrapped with ``club_member_required``
    via :meth:`as_view`.
    """

    @classmethod
    def as_view(cls, **initkwargs):
        view = super().as_view(**initkwargs)
        return club_member_required(view)

    def get_character_or_404(self, request):
        """Get selected character or raise Http404."""
        character = selected_character(request)
        if character is None:
            raise Http404("No character selected.")
        return character

    def get_club_object_or_404(self, request, model, **kwargs):
        """Wrapper for club_get_object_or_404 with request.club scoping."""
        return club_get_object_or_404(request, model, **kwargs)

    def htmx_modal_response(self, request, template, context):
        """Render modal fragment for HTMX GET."""
        return render(request, template, context)

    def htmx_trigger_response(self, triggers, status=204, **kwargs):
        """Return HX-Trigger response for successful POST."""
        return hx_response(trigger=triggers, status=status, **kwargs)

    def htmx_error_response(self, request, template, context, status=400):
        """Re-render modal with error for failed POST."""
        response = render(request, template, context)
        response.status_code = status
        return response
