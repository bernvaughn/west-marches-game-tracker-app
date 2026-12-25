from django.shortcuts import render
from django.urls import reverse

from accounts.permissions import admin_or_gm_required


@admin_or_gm_required
def help_page(request, club_slug):
    context = {
        "mcp_url": request.build_absolute_uri(reverse("mcp_club", args=[request.club.slug])),
    }
    return render(request, "agent_access/help.html", context)
