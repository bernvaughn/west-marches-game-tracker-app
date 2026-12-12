"""Enchantment views for club admins."""
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.http import require_POST
from django.views.generic import ListView, CreateView, UpdateView, DeleteView

from accounts.htmx import hx_response, is_htmx, render_modal_or_page
from accounts.permissions import club_admin_required
from items.models import Enchantment, Item
from items.enchantment_forms import EnchantmentForm
from items.enchanting import generated_name
from items.models import ItemTag


@method_decorator(club_admin_required, name="dispatch")
class EnchantmentListView(ListView):
    """List all enchantments for the club, with retired toggle."""
    model = Enchantment
    template_name = "items/enchantments/list.html"
    context_object_name = "enchantments"
    paginate_by = 20

    def get_queryset(self):
        # By default, hide retired enchantments
        show_retired = self.request.GET.get("show_retired") == "true"
        queryset = Enchantment.objects.filter(club=self.request.club)
        if not show_retired:
            queryset = queryset.filter(retired=False)
        return queryset.annotate(
            generated_count=Count("generated_items")
        ).order_by("retired", "name_pattern")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["club"] = self.request.club
        context["show_retired"] = self.request.GET.get("show_retired") == "true"
        return context


@method_decorator(club_admin_required, name="dispatch")
class EnchantmentCreateView(CreateView):
    """Create a new enchantment."""
    model = Enchantment
    form_class = EnchantmentForm
    template_name = "items/enchantments/form.html"
    success_url = "items:enchantments"

    def get_form(self, form_class=None):
        if form_class is None:
            form_class = self.get_form_class()
        kwargs = self.get_form_kwargs()
        # Extract data and files for positional args
        data = kwargs.pop('data', None)
        files = kwargs.pop('files', None)
        return form_class(self.request.club, data, files, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        # Remove club from kwargs since we pass it as positional arg
        kwargs.pop("club", None)
        return kwargs

    def get_context_data(self, **kwargs):
        # Don't call super().get_context_data() in CreateView as it tries to access self.object
        context = {
            'view': self,
            'form': kwargs.get('form', self.get_form()),
        }
        context["club"] = self.request.club
        context["enchantments_url"] = reverse("items:enchantments", kwargs={"club_slug": self.request.club.slug})
        # Eligible bases for preview: items that can be enchanted
        context["eligible_bases"] = Item.objects.filter(club=self.request.club).order_by("name")
        return context

    def form_valid(self, form):
        try:
            with transaction.atomic():
                form.save()
                # Guard the sync call in case it's not implemented yet
                try:
                    _sync_enchantment(form.instance)
                except NotImplementedError:
                    pass
            messages.success(self.request, "Enchantment created.")
        except IntegrityError:
            form.add_error("name_pattern", "An enchantment with this pattern already exists.")
            return self.form_invalid(form)
        return redirect("items:enchantments", club_slug=self.request.club.slug)

    def post(self, request, *args, **kwargs):
        form = self.get_form()
        if form.is_valid():
            return self.form_valid(form)
        return self.form_invalid(form)


@method_decorator(club_admin_required, name="dispatch")
class EnchantmentEditView(UpdateView):
    """Edit an enchantment."""
    model = Enchantment
    form_class = EnchantmentForm
    template_name = "items/enchantments/form.html"
    success_url = "items:enchantments"

    def get_form(self, form_class=None):
        if form_class is None:
            form_class = self.get_form_class()
        kwargs = self.get_form_kwargs()
        # Extract data and files for positional args
        data = kwargs.pop('data', None)
        files = kwargs.pop('files', None)
        return form_class(self.request.club, data, files, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        # Remove club from kwargs since we pass it as positional arg
        kwargs.pop("club", None)
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["club"] = self.request.club
        context["enchantments_url"] = reverse("items:enchantments", kwargs={"club_slug": self.request.club.slug})
        # Eligible bases for preview: items that can be enchanted
        context["eligible_bases"] = Item.objects.filter(club=self.request.club).order_by("name")
        return context

    def form_valid(self, form):
        try:
            with transaction.atomic():
                form.save()
                # Guard the sync call in case it's not implemented yet
                try:
                    _sync_enchantment(form.instance)
                except NotImplementedError:
                    pass
            messages.success(self.request, "Enchantment updated.")
        except IntegrityError:
            form.add_error("name_pattern", "An enchantment with this pattern already exists.")
            return self.form_invalid(form)
        return redirect("items:enchantments", club_slug=self.request.club.slug)

    def post(self, request, *args, **kwargs):
        form = self.get_form()
        if form.is_valid():
            return self.form_valid(form)
        return self.form_invalid(form)


@method_decorator(club_admin_required, name="dispatch")
class EnchantmentRetireView(View):
    """Retire an enchantment."""
    def post(self, request, pk, **kwargs):
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        enchantment = get_object_or_404(Enchantment.objects.filter(club=request.club), pk=pk)
        enchantment.retired = True
        enchantment.save(update_fields=["retired"])
        messages.success(request, "Enchantment retired.")
        if is_htmx(request):
            return hx_response(trigger={"enchantmentsChanged": True})
        return redirect("items:enchantments", club_slug=request.club.slug)


@method_decorator(club_admin_required, name="dispatch")
class EnchantmentRestoreView(View):
    """Restore a retired enchantment."""
    def post(self, request, pk, **kwargs):
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        enchantment = get_object_or_404(Enchantment.objects.filter(club=request.club), pk=pk)
        enchantment.retired = False
        enchantment.save(update_fields=["retired"])
        messages.success(request, "Enchantment restored.")
        if is_htmx(request):
            return hx_response(trigger={"enchantmentsChanged": True})
        return redirect("items:enchantments", club_slug=request.club.slug)


@method_decorator(club_admin_required, name="dispatch")
class EnchantmentDeleteView(View):
    """Delete an enchantment."""
    def post(self, request, pk, **kwargs):
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        enchantment = get_object_or_404(Enchantment.objects.filter(club=request.club), pk=pk)
        item_count = enchantment.generated_count
        enchantment.delete()
        messages.success(request, f"Deleted {enchantment.name_pattern}. Removed from {item_count} generated items.")
        if is_htmx(request):
            return hx_response(trigger={"enchantmentsChanged": True, "appModalClose": True})
        return redirect("items:enchantments", club_slug=request.club.slug)


def _sync_enchantment(enchantment):
    """Sync generated items for an enchantment (guard against NotImplementedError)."""
    try:
        from .enchanting import sync_generated_items
        sync_generated_items(enchantment=enchantment)
    except NotImplementedError:
        # This is expected before the lifecycle child implements it
        pass


@club_admin_required
def enchantment_preview(request, **kwargs):
    """Preview view for enchantment form values."""
    if request.method == "POST":
        form = EnchantmentForm(request.club, request.POST)
        if form.is_valid():
            # Create a temporary enchantment to preview
            unsaved_enchantment = form.save(commit=False)
            sample_base = request.POST.get('sample_base', '')
            if sample_base:
                try:
                    base_item = Item.objects.filter(club=request.club, pk=int(sample_base)).first()
                    if base_item:
                        generated_name = generated_name(
                            base_item, unsaved_enchantment, 
                            request.POST.get('first_choice', '') if request.POST.get('first_choice') else ''
                        )
                        # Add to context for preview
                        context = {
                            'generated_name': generated_name,
                            'price': base_item.value_cp + unsaved_enchantment.flat_cp * base_item.value_units,
                            'eligible_count': 0,  # This would need to be calculated
                            'sample_base': sample_base,
                        }
                        return render(request, 'items/enchantments/_preview.html', context)
                except (ValueError, Item.DoesNotExist):
                    pass
    return render(request, 'items/enchantments/_preview.html', {})