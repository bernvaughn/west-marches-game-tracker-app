"""Read-only spell pages for every club member."""

from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, render

from accounts.permissions import club_member_required, is_club_admin
from character_options.models import CharacterClass
from character_options.views_content import srd_context
from spells.forms import LEVEL_CHOICES
from spells.models import SCHOOLS, Spell
from spells.views_admin import PAGE_SIZE, filter_spells


@club_member_required
def spell_list(request, club_slug):
    """List the club's spells. Members who are not club admins see only active spells."""
    club = request.club
    manage = is_club_admin(request.user, club)
    params = request.GET if manage else {k: v for k, v in request.GET.items() if k in FILTERS}
    qs, chosen = filter_spells(club, params)
    if not manage:
        qs = qs.filter(is_active=True)
    classes = CharacterClass.objects.for_club(club).order_by("name")
    if not manage:
        classes = classes.filter(is_active=True)
    page_obj = Paginator(qs, PAGE_SIZE).get_page(request.GET.get("page"))
    ctx = {
        "club": club,
        "manage": manage,
        "page_obj": page_obj,
        "rows": list(page_obj),
        "page_range": list(
            page_obj.paginator.get_elided_page_range(page_obj.number, on_each_side=2, on_ends=1)
        ),
        "chosen": chosen,
        "levels": LEVEL_CHOICES,
        "schools": SCHOOLS,
        "classes": classes,
        **srd_context(list(page_obj)),
    }
    return render(request, "spells/browse_list.html", ctx)


FILTERS = ("level", "school", "class")


@club_member_required
def spell_detail(request, club_slug, pk):
    club = request.club
    manage = is_club_admin(request.user, club)
    spell = get_object_or_404(Spell.objects.for_club(club).prefetch_related("classes"), pk=pk)
    if not manage and not spell.is_active:
        raise Http404
    ctx = {
        "club": club,
        "manage": manage,
        "spell": spell,
        "scaling_columns": spell.scaling_table.get("columns", []),
        "scaling_rows": spell.scaling_table.get("rows", []),
        **srd_context([spell]),
    }
    return render(request, "spells/browse_detail.html", ctx)


@club_member_required
def spell_text(request, club_slug, pk):
    """The description and scaling of one spell, as a fragment for a Details box."""
    club = request.club
    spell = get_object_or_404(Spell.objects.for_club(club), pk=pk)
    if not is_club_admin(request.user, club) and not spell.is_active:
        raise Http404
    ctx = {
        "spell": spell,
        "scaling_columns": spell.scaling_table.get("columns", []),
        "scaling_rows": spell.scaling_table.get("rows", []),
    }
    return render(request, "spells/_spell_text.html", ctx)
