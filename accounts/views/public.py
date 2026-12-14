import logging

from django.conf import settings
from django.shortcuts import render

from config import plans as plan_config
from core.changelog import ChangelogError, load_changelog

logger = logging.getLogger(__name__)


def about(request):
    return render(request, "public/about.html")


def plans(request):
    return render(request, "public/plans.html", {"plans": plan_config.PLANS})


def changelog(request):
    try:
        releases = load_changelog()
        error = False
    except ChangelogError:
        logger.warning("The changelog could not be loaded.", exc_info=True)
        releases = []
        error = True
    return render(
        request,
        "public/changelog.html",
        {"releases": releases, "current_version": settings.APP_VERSION, "error": error},
    )
