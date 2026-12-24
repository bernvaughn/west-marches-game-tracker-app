"""Spell pick pages: choose with a preview, remove a pick, and the history."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from character_build import hit_points, numbers
from character_build.build import load_build
from character_options.models import CharacterClass
from player_characters import life, setup
from player_characters.access import require_inventory_access
from player_characters.models import Character

from . import casting, grants, pick_service, picks, setup_checks, swaps
from .forms_picks import LISTS, ChooseForm, RemoveForm
from .models import CharacterSpell


def _load(request, pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    require_inventory_access(request.user, character)
    return character


def _page_url(request, character):
    return reverse("spells:choose", args=[request.club.slug, character.pk])


def _spell_blocks(request, character, membership, state, form, picked):
    """Return one block for each source with its lists, picks and offered spells."""
    worked = numbers.sheet_numbers(character, build=state)
    limit = pick_service.limits(character, build=state)
    now = timezone.now()
    blocks = []
    found = casting.sources(character, build=state)
    granted = grants.for_character(character, build=state)
    expanded = {(g.source_key, g.spell.pk): g for g in granted if not g.always_prepared}
    list_ids = {s.list_class_id for s in found if s.list_class_id is not None}
    list_names = dict(CharacterClass.objects.filter(pk__in=list_ids).values_list("pk", "name"))
    for source in found:
        lists = []
        for list_name, title in LISTS:
            rows = [p for p in picked if p.source_key == source.key and p.list == list_name]
            offered = []
            name = f"pick-{source.key}-{list_name}"
            if form is not None and name in form.fields:
                bound = {str(v) for v in form[name].value() or []}
                offered = [
                    {
                        "spell": s,
                        "value": str(s.pk),
                        "checked": str(s.pk) in bound,
                        "own_number": casting.own_number(s, source, worked),
                        "id": f"id_{name}_{s.pk}",
                        "from": _from(expanded, source.key, s),
                    }
                    for s in form.spells[name]
                ]
            ticked = sum(1 for o in offered if o["checked"])
            total = len(rows) + ticked
            cap = limit.get((source.key, list_name))
            lists.append(
                {
                    "list": list_name,
                    "title": title,
                    "name": name,
                    "count": len(rows),
                    "limit": limit.get((source.key, list_name)),
                    "picks": [_pick_row(request, p, membership, now) for p in rows],
                    "offered": offered,
                    "ticked": ticked,
                    "total": total,
                    "left": max(cap - total, 0) if cap is not None else None,
                    "over": max(total - cap, 0) if cap is not None else 0,
                }
            )
        granted_rows = [g for g in granted if g.always_prepared and g.source_key == source.key]
        has_field = form is not None and any(
            f"pick-{source.key}-{n}" in form.fields for n, _t in LISTS
        )
        empty = (
            has_field
            and not granted_rows
            and not any(lst["offered"] or lst["picks"] for lst in lists)
        )
        blocks.append(
            {
                "source": source,
                "empty_reason": setup_checks.empty_reason(character, source) if empty else "",
                "list_name": _list_name(source, list_names),
                "class_level": source.class_level if source.class_id else None,
                "attack": worked.get(("spell_attack", source.key)),
                "dc": worked.get(("spell_dc", source.key)),
                "lists": lists,
                "granted": [
                    {
                        "spell": g.spell,
                        "from": g.from_name,
                        "own": casting.own_number(g.spell, source, worked),
                    }
                    for g in sorted(granted, key=lambda g: (g.spell.level, g.spell.name))
                    if g.always_prepared and g.source_key == source.key
                ],
                "list_note": (
                    f"Uses the {list_names[source.list_class_id]} spell list"
                    if source.list_class_id in list_names
                    else ""
                ),
                "spellbook_note": (
                    source.class_id is not None and source.label.strip().lower() == "wizard"
                ),
            }
        )
    return blocks


def _list_name(source, list_names):
    """Return the name of the spell list a source uses."""
    if source.list_class_id is None:
        return "any class"
    if source.list_class_id == source.class_id:
        return source.label
    return list_names.get(source.list_class_id, "")


def _from(expanded, key, spell):
    grant = expanded.get((key, spell.pk))
    return grant.from_name if grant is not None else ""


def _pick_row(request, pick, membership, now):
    return {
        "pick": pick,
        "can_remove": picks.can_remove(membership, pick, now=now),
        "staff": hit_points.can_correct(membership, pick.character),
        "url": reverse("spells:remove", args=[request.club.slug, pick.character_id, pick.pk]),
    }


def _render(request, character, *, form=None, preview=None, preview_problems=(), status=200):
    membership = getattr(request, "membership", None)
    state = load_build(character)
    sources = casting.sources(character, build=state)
    picked = list(picks.for_character(character))
    for p in picked:
        p.character = character
    can_choose = pick_service.may_choose(membership, character)
    if can_choose and form is None:
        form = _form(character, sources, picked, membership, state)
    keys = {s.key for s in sources}
    blocks = _spell_blocks(request, character, membership, state, form, picked)
    levels, schools = _filter_choices(blocks)
    ctx = {
        "character": character,
        "club": request.club,
        "form": form if can_choose else None,
        "blocks": blocks,
        "filter_levels": levels,
        "filter_schools": schools,
        "show_tally": any(
            lst["limit"] is not None or lst["total"] for b in blocks for lst in b["lists"]
        ),
        "has_offers": any(lst["offered"] for b in blocks for lst in b["lists"]),
        "other_picks": [
            _pick_row(request, p, membership, timezone.now())
            for p in picked
            if p.source_key not in keys
        ],
        "swap_offers": [
            {
                "label": f"{o.source_label} level {o.class_level}",
                "url": reverse("spells:swap", args=[request.club.slug, character.pk, o.pk]),
            }
            for o in swaps.open_offers(character)
        ]
        if can_choose
        else [],
        "preview": preview,
        "preview_problems": list(preview_problems),
        "ticked": [(n, form[n].value() or []) for n in form.names] if preview and form else [],
        "can_choose": can_choose,
        "block_reason": "" if life.can_act(character) else life.act_block_reason(character),
        "sheet_url": reverse("characters:detail", args=[request.club.slug, character.pk]),
        "history_url": reverse("spells:history", args=[request.club.slug, character.pk]),
        "page_url": _page_url(request, character),
    }
    return render(request, "spells/choose.html", ctx, status=status)


def _filter_choices(blocks):
    """Return the levels and schools on offer as (value, label) pairs."""
    levels, schools = set(), {}
    for block in blocks:
        for lst in block["lists"]:
            for o in lst["offered"]:
                levels.add(o["spell"].level)
                if o["spell"].school:
                    schools[o["spell"].school] = o["spell"].get_school_display()
    level_pairs = [(str(n), "Cantrip" if n == 0 else f"Level {n}") for n in sorted(levels)]
    return level_pairs, sorted(schools.items(), key=lambda kv: kv[1])


def _form(character, sources, picked, membership, state, data=None):
    have = {(p.source_key, p.spell_id) for p in picked}
    offers = []
    spells = {}
    granted = grants.for_character(character, build=state)
    can_correct = hit_points.can_correct(membership, character)
    for source in sources:
        if not can_correct and picks.is_grant_only(source, granted):
            continue
        for list_name, _title in LISTS:
            found = [
                s
                for s in picks.available(character, source, list_name, build=state)
                if (source.key, s.pk) not in have
            ]
            offers.append((source, list_name, found))
            spells[f"pick-{source.key}-{list_name}"] = found
    form = ChooseForm(data, offers=offers)
    form.spells = spells
    return form


@club_member_required
def choose(request, club_slug, pk):
    """Show the page (GET), preview the ticked spells, or confirm them (POST)."""
    character = _load(request, pk)
    if request.method != "POST":
        return _render(request, character)
    membership = getattr(request, "membership", None)
    if not pick_service.may_choose(membership, character):
        raise PermissionDenied
    state = load_build(character)
    picked = list(picks.for_character(character))
    form = _form(
        character, casting.sources(character, build=state), picked, membership, state, request.POST
    )
    try:
        if not form.is_valid():
            raise ValidationError("Check the spells you ticked.")
        chosen = form.picks()
        if request.POST.get("action") != "confirm":
            if not chosen:
                raise ValidationError("Tick at least one spell.")
            block = pick_service.preview(character, chosen, build=state)
            problems = [lst["over"] for b in block for lst in b["lists"] if lst["over"]]
            return _render(request, character, form=form, preview=block, preview_problems=problems)
        pick_service.choose(character, chosen, by=membership)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
        return _render(request, character, form=form, status=400)
    messages.success(request, _saved_message(character))
    return setup.redirect_after_save(request, character, "spells", _page_url(request, character))


def _saved_message(character):
    """Say the spells are saved, and how many are still owed."""
    state = load_build(character)
    counts = picks.counts_for([character]).get(character.pk, {})
    owed = 0
    for key, cap in pick_service.limits(character, build=state, worn=None).items():
        if cap is not None:
            owed += max(0, cap - counts.get(key, 0))
    if not owed:
        return "Your spells are saved."
    labels = ", ".join(pick_service.missing(character, {character.pk: counts}, build=state))
    noun = "spell" if owed == 1 else "spells"
    return f"Your spells are saved. You still owe {owed} {noun}: {labels}."


@club_member_required
@require_POST
def remove(request, club_slug, pk, pick_pk):
    """The owner undoes a pick for 24 hours. A GM or club admin removes it with a note."""
    character = _load(request, pk)
    membership = getattr(request, "membership", None)
    pick = get_object_or_404(
        CharacterSpell.objects.select_related("character", "spell"), pk=pick_pk, character=character
    )
    if not picks.can_remove(membership, pick):
        raise PermissionDenied
    form = RemoveForm(request.POST)
    try:
        if not form.is_valid():
            raise ValidationError("Keep the note short.")
        pick_service.remove(pick, by=membership, note=form.cleaned_data["note"])
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "The spell is removed.")
    return redirect(_page_url(request, character))


@club_member_required
@require_GET
def history(request, club_slug, pk):
    """List every add and remove, newest first."""
    character = _load(request, pk)
    ctx = {
        "character": character,
        "club": request.club,
        "entries": pick_service.history(character),
        "page_url": _page_url(request, character),
    }
    return render(request, "spells/history.html", ctx)
