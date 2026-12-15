"""Shared notice text for the catalogue item limit."""

from django.urls import reverse
from django.utils.html import format_html


def plan_notice(exc):
    """The limit sentence with a link to the plans page."""
    return format_html('{} <a href="{}">See the plans</a>', exc.message, reverse("plans"))
