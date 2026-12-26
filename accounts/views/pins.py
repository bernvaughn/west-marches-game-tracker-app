"""Pin, unpin and reorder the links a GM shows on the club home (U572).

A ``NavPin`` row stores one pinned link per membership. Only nav entries that
are visible to this person can be pinned, and the list is capped at 12.
htmx POSTs swap the ``#home-pinned`` section (and, for pin/unpin, the one
changed "All tools" row out-of-band); a normal POST redirects home.
"""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from ..htmx import is_htmx
from ..models import Membership, NavPin
from ..navigation import entries_for
from ..permissions import admin_or_gm_required
from ..templatetags.accounts_tags import menu_sections

MAX_PINS = 12


def home_sections(request):
    """Menu sections shown on the GM home: every group except account/siteadmin."""
    nav = entries_for(request)
    return [
        (key, heading, icon, links)
        for key, heading, icon, links in menu_sections(nav)
        if key not in ("account", "siteadmin")
    ]


def pinnable(request):
    """url_name -> NavLink for the links this person may pin (first section wins).

    ``club_home`` itself is never pinnable.
    """
    options = {}
    for _key, _heading, _icon, links in home_sections(request):
        for link in links:
            if link.url_name == "club_home":
                continue
            options.setdefault(link.url_name, link)
    return options


def _visible_pins(membership, options):
    """This membership's pins that point to still-visible links, in order.

    Each returned pin carries label, url and icon from its nav entry so the
    template can render it directly.
    """
    rows = []
    for pin in membership.nav_pins.all():
        link = options.get(pin.url_name)
        if link is None:
            continue  # hidden: the row stays in the database, but is not shown
        pin.label = link.label
        pin.url = link.url
        pin.icon = link.icon
        rows.append(pin)
    return rows


def pin_rows(request):
    """The visible pins for this request's membership, in position order."""
    membership = getattr(request, "membership", None)
    if membership is None:
        return []
    return _visible_pins(membership, pinnable(request))


def suggested(request):
    """The pinnable links with a nav keyboard shortcut, in SHORTCUTS order."""
    from ..keyboard_shortcuts import SHORTCUTS

    options = pinnable(request)
    result = []
    for sc in SHORTCUTS:
        if sc.action != "nav" or sc.url_name is None:
            continue
        link = options.get(sc.url_name)
        if link is not None:
            result.append((sc, link))
    return result


def home_context(request):
    """Context for the home context blocks: Pinned, Suggested, All tools."""
    pins = pin_rows(request)
    return {
        "pins": pins,
        "section_title": "Pinned" if pins else "Suggested",
        "suggested": suggested(request),
        "sections": home_sections(request),
        "pinned_names": {pin.url_name for pin in pins},
        "can_pin": getattr(request, "membership", None) is not None,
        "max_pins": MAX_PINS,
    }


def _pins_fragment(request, *, error=None, oob_link=None, moved=None):
    """Render the pinned section, optionally with the updated tool row OOB."""
    ctx = home_context(request)
    ctx["section_title"] = "Pinned" if ctx["pins"] else "Suggested"
    if error is not None:
        ctx["error"] = error
    if oob_link is not None:
        ctx["oob_link"] = oob_link
    if moved is not None:
        ctx["moved"] = moved  # the template autofocuses this row's link
    return render(request, "accounts/_home_pins.html", ctx)


def _locked_membership(request):
    """The request's membership, row-locked inside a transaction."""
    return Membership.objects.select_for_update().get(pk=request.membership.pk)


@require_POST
@admin_or_gm_required
def pin(request, club_slug):
    if request.membership is None:
        raise PermissionDenied
    url_name = request.POST.get("url_name", "").strip()
    options = pinnable(request)
    if url_name not in options:
        return HttpResponseBadRequest("That link cannot be pinned.")
    link = options[url_name]
    error = None
    created = False
    with transaction.atomic():
        membership = _locked_membership(request)
        pins = _visible_pins(membership, options)
        if any(pin.url_name == url_name for pin in pins):
            # A repeat pin changes nothing.
            pass
        elif len(pins) >= MAX_PINS:
            error = "You can pin 12 links. Unpin one first."
        else:
            position = max([pin.position for pin in pins], default=-1) + 1
            NavPin.objects.create(membership=membership, url_name=url_name, position=position)
            created = True
    if is_htmx(request):
        return _pins_fragment(request, error=error, oob_link=link if created else None)
    if error:
        messages.error(request, error)
    return redirect("club_home", club_slug=request.club.slug)


@require_POST
@admin_or_gm_required
def unpin(request, club_slug):
    if request.membership is None:
        raise PermissionDenied
    url_name = request.POST.get("url_name", "").strip()
    options = pinnable(request)
    link = options.get(url_name)  # None for a hidden pin: no row to refresh
    deleted = False
    with transaction.atomic():
        membership = _locked_membership(request)
        deleted = NavPin.objects.filter(membership=membership, url_name=url_name).delete()[0] > 0
    if is_htmx(request):
        return _pins_fragment(request, oob_link=link if deleted else None)
    return redirect("club_home", club_slug=request.club.slug)


@require_POST
@admin_or_gm_required
def move(request, club_slug):
    if request.membership is None:
        raise PermissionDenied
    url_name = request.POST.get("url_name", "").strip()
    direction = request.POST.get("direction")
    if direction not in ("up", "down"):
        return HttpResponseBadRequest("Give direction up or down.")
    options = pinnable(request)
    with transaction.atomic():
        membership = _locked_membership(request)
        pins = _visible_pins(membership, options)
        index = next((i for i, pin in enumerate(pins) if pin.url_name == url_name), None)
        if index is None:
            return HttpResponseBadRequest("That link is not pinned.")
        if direction == "up" and index > 0:
            other = index - 1
        elif direction == "down" and index < len(pins) - 1:
            other = index + 1
        else:
            other = None
        if other is not None:
            pins[index].position, pins[other].position = (
                pins[other].position,
                pins[index].position,
            )
            pins[index].save(update_fields=["position"])
            pins[other].save(update_fields=["position"])
            for new_position, pin in enumerate(_visible_pins(membership, options)):
                if pin.position != new_position:
                    pin.position = new_position
                    pin.save(update_fields=["position"])
    if is_htmx(request):
        return _pins_fragment(request, moved=url_name)
    return redirect("club_home", club_slug=request.club.slug)
