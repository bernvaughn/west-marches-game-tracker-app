"""Club admin views for spells."""

from types import SimpleNamespace

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.permissions import club_admin_required
from character_options.editions import BOTH, edition_q
from character_options.models import CharacterClass
from character_options.views_content import srd_context
from spells.forms import LEVEL_CHOICES, SpellForm
from spells.models import GRANTED_SPELL_DELETE_MESSAGE, SCHOOLS, FeatureSpell, Spell

SPELL_KIND = SimpleNamespace(singular="Spell", plural="Spells")
PAGE_SIZE = 100


def _spell(club, pk):
    return get_object_or_404(Spell.objects.for_club(club).prefetch_related("classes"), pk=pk)


def _list_url(club):
    return reverse("spell_admin:list", args=[club.slug])


def _detail_url(spell):
    return reverse("spell_admin:detail", args=[spell.club.slug, spell.pk])


def _filtered(club, params):
    """Return the filtered queryset and the filter values that were valid."""
    qs = Spell.objects.for_club(club).prefetch_related("classes").order_by("level", "name")
    chosen = {}
    level = params.get("level", "")
    if level.isdigit() and 0 <= int(level) <= 9:
        qs = qs.filter(level=int(level))
        chosen["level"] = level
    school = params.get("school", "")
    if school in dict(SCHOOLS):
        qs = qs.filter(school=school)
        chosen["school"] = school
    class_pk = params.get("class", "")
    if class_pk.isdigit() and CharacterClass.objects.for_club(club).filter(pk=class_pk).exists():
        qs = qs.filter(classes=int(class_pk))
        chosen["class"] = class_pk
    edition = params.get("edition", "")
    if edition in ("2014", "2024"):
        qs = qs.filter(edition_q(edition))
        chosen["edition"] = edition
    elif edition == "both":
        qs = qs.filter(edition=BOTH)
        chosen["edition"] = edition
    active = params.get("active", "")
    if active in ("on", "off"):
        qs = qs.filter(is_active=active == "on")
        chosen["active"] = active
    return qs, chosen


@club_admin_required
def spell_list(request, club_slug):
    """List the club's spells with filters."""
    club = request.club
    qs, chosen = _filtered(club, request.GET)
    page_obj = Paginator(qs, PAGE_SIZE).get_page(request.GET.get("page"))
    ctx = {
        "club": club,
        "page_obj": page_obj,
        "rows": list(page_obj),
        "page_range": list(
            page_obj.paginator.get_elided_page_range(page_obj.number, on_each_side=2, on_ends=1)
        ),
        "chosen": chosen,
        "levels": LEVEL_CHOICES,
        "schools": SCHOOLS,
        "classes": CharacterClass.objects.for_club(club).order_by("name"),
        **srd_context(list(page_obj)),
    }
    return render(request, "spells/spell_list.html", ctx)


def _form_view(request, club, instance):
    is_create = instance is None
    form = SpellForm(request.POST or None, instance=instance, club=club)
    if request.method == "POST" and form.is_valid():
        try:
            spell = form.save()
        except IntegrityError:
            form.add_error("name", "A spell with this name already exists.")
        else:
            messages.success(request, "Spell added." if is_create else "Spell saved.")
            return redirect(_detail_url(spell))
    ctx = {
        "club": club,
        "form": form,
        "spell": instance,
        "is_create": is_create,
        "page_title": "New spell" if is_create else f"Edit {instance.name}",
        "list_url": _detail_url(instance) if instance else _list_url(club),
    }
    return render(request, "spells/spell_form.html", ctx, status=400 if form.errors else 200)


@club_admin_required
def spell_create(request, club_slug):
    return _form_view(request, request.club, None)


@club_admin_required
def spell_edit(request, club_slug, pk):
    return _form_view(request, request.club, _spell(request.club, pk))


@club_admin_required
def spell_detail(request, club_slug, pk):
    club = request.club
    spell = _spell(club, pk)
    ctx = {
        "club": club,
        "spell": spell,
        "picked": spell.picks.count(),
        "scaling_columns": spell.scaling_table.get("columns", []),
        "scaling_rows": spell.scaling_table.get("rows", []),
        **srd_context([spell]),
    }
    return render(request, "spells/spell_detail.html", ctx)


def _set_active(request, pk, active):
    spell = _spell(request.club, pk)
    spell.is_active = active
    spell.save(update_fields=["is_active"])
    messages.success(request, f"{spell.name} is {'on' if active else 'off'}.")
    target = request.POST.get("next", "")
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        return redirect(target)
    return redirect(_list_url(request.club))


@club_admin_required
@require_POST
def spell_turn_off(request, club_slug, pk):
    return _set_active(request, pk, False)


@club_admin_required
@require_POST
def spell_turn_on(request, club_slug, pk):
    return _set_active(request, pk, True)


def _blocker(spell):
    if spell.grants.exists():
        return GRANTED_SPELL_DELETE_MESSAGE
    picks = spell.picks.count()
    if picks:
        return f"Picked by {picks} character{'s' if picks != 1 else ''}. Turn it off instead."
    if spell.is_srd:
        return "SRD spells cannot be deleted. Turn it off instead."
    return ""


@club_admin_required
def spell_delete(request, club_slug, pk):
    club = request.club
    spell = _spell(club, pk)
    blocker = _blocker(spell)
    if request.method == "POST" and not blocker:
        try:
            spell.delete()
        except ProtectedError as exc:
            if any(isinstance(row, FeatureSpell) for row in exc.protected_objects):
                blocker = GRANTED_SPELL_DELETE_MESSAGE
            else:
                blocker = "Picked by a character. Turn it off instead."
        else:
            messages.success(request, "Spell deleted.")
            return redirect(_list_url(club))
    if request.method == "POST":
        messages.error(request, blocker)
        return redirect(_detail_url(spell))
    ctx = {
        "club": club,
        "kind_obj": SPELL_KIND,
        "option": spell,
        "blocker": blocker,
        "confirm_url": reverse("spell_admin:delete", args=[club.slug, spell.pk]),
        "list_url": _list_url(club),
        "page_title": f"Delete {spell.name}?",
    }
    return render(request, "character_options/delete.html", ctx)
