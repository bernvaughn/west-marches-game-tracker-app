@method_decorator(club_admin_required, name="dispatch")
class EnchantmentCreateView(ClubScopedMixin, View):
    """Full-page form to create a new enchantment."""
    def get(self, request, club_slug):
        form = EnchantmentForm(request.club)
        ctx = {
            "club": request.club,
            "form": form,
            "page_title": "New enchantment",
        }
        return render(request, "items/enchantments/form.html", ctx)

    def post(self, request, club_slug):
        form = EnchantmentForm(request.club, data=request.POST)
        if form.is_valid():
            try:
                with transaction.atomic():
                    form.save()
            except IntegrityError:
                form.add_error(
                    "name_pattern",
                    "An enchantment with this pattern already exists.",
                )
            else:
                messages.success(request, "Enchantment created.")
                return redirect("items:enchantments")
        ctx = {
            "club": request.club,
            "form": form,
            "page_title": "New enchantment",
        }
        return render(request, "items/enchantments/form.html", ctx)