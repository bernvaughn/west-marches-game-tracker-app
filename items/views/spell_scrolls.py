"""Views for spell scroll import."""
from django.contrib import messages
from django.shortcuts import redirect, render
from django.views import View
from django.utils.decorators import method_decorator

from accounts.permissions import club_admin_required
from . import spell_scrolls


class SpellScrollView(View):
    @method_decorator(club_admin_required)
    def get(self, request, pk):
        spell_scrolls.import_spell_scrolls(request, pk)
        return redirect("items:index")

    def post(self, request, pk):
        form = spell_scrolls.SpellScrollImportForm(request.POST)
        if not form.is_valid():
            return render(request, "items/spell_scrolls.html", {"form": form})
        result = spell_scrolls.import_spell_scrolls(request, pk, form.get_prices_cp())
        messages.success(
            request,
            f"Added {result.added} spell scrolls. Skipped {result.skipped_existing} that already exist.",
        )
        return redirect("items:index")