"""Item note editor (U122): a player's private note on one inventory item.

Only the character's owner may add or change a note. Game masters, club admins
and site admins who can see the inventory may read a note as plain text, but
never edit it.
"""

from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect

from accounts.htmx import in_place_or_redirect, is_htmx, render_modal_or_page
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from items.models import Item
from ledger.services import item_quantities

from ..access import owns_character, require_inventory_access
from ..forms_notes import NoteForm
from ..models import Character
from ..notes import NoteError, item_notes, set_note
from ..sheet_context import mark_row_flash


@club_member_required
def note(request, club_slug, pk, item_pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    item = club_get_object_or_404(request, Item, pk=item_pk)
    require_inventory_access(request.user, character)
    owner = owns_character(request.user, character)
    owned = item_quantities(character).get(item.pk, 0)
    if owned < 1:
        raise Http404("The character owns none of this item.")
    text = item_notes(character).get(item.pk, "")
    read_only = not owner
    if read_only:
        # Authorised readers (game master, club admin, site admin) see the
        # note as plain text. Without a note there is nothing to show.
        if not text:
            raise Http404("This item has no note.")
        if request.method == "POST":
            raise PermissionDenied
    sheet = redirect("characters:detail", club_slug=club_slug, pk=character.pk)
    sheet_url = sheet.url
    if request.method == "POST":
        form = NoteForm(request.POST)
        if form.is_valid():
            try:
                result = set_note(character, item, form.cleaned_data["text"], request.user)
            except NoteError as exc:
                form.add_error(None, str(exc))
            else:
                verb = "Cleared" if result is None else "Saved"
                if is_htmx(request):
                    mark_row_flash(request, character, [item.pk])
                return in_place_or_redirect(
                    request,
                    sheet_url,
                    message=f"{verb} note for {item}.",
                    events=("sheetInventoryChanged",),
                )
    else:
        form = NoteForm(initial={"text": text})
    return render_modal_or_page(
        request,
        "player_characters/characters/_note_modal.html",
        "player_characters/characters/note.html",
        {
            "character": character,
            "item": item,
            "form": form,
            "read_only": read_only,
            "note_text": text,
        },
    )
