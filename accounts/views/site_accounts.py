from urllib.parse import urlencode

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from config import plans

from ..forms.site_accounts import AccountPlanForm
from ..models import Plan, User
from ..permissions import site_admin_required
from ..starter_content import seed_pending_starters

PAGE_SIZE = 50


@site_admin_required
def account_list(request):
    q = request.GET.get("q", "").strip()
    users = User.objects.annotate(
        owned=Count("owned_clubs", filter=Q(owned_clubs__demo_sandbox__isnull=True))
    ).order_by("email")
    if q:
        users = users.filter(email__icontains=q)
    page_obj = Paginator(users, PAGE_SIZE).get_page(request.GET.get("page"))
    return render(
        request,
        "accounts/site_accounts/list.html",
        {"page_obj": page_obj, "q": q, "plan_choices": Plan.choices},
    )


@site_admin_required
@require_POST
def account_plan(request, pk):
    user = get_object_or_404(User, pk=pk)
    form = AccountPlanForm(request.POST)
    if not form.is_valid():
        return HttpResponseBadRequest("Invalid plan.")
    plan = form.cleaned_data["plan"]
    user.plan = plan
    with transaction.atomic():
        user.save(update_fields=["plan"])
        for club in user.owned_clubs.filter(demo_sandbox__isnull=True):
            seed_pending_starters(club)
    messages.success(request, f"{user.email} is now on the {plans.PLAN_NAMES[plan]} plan.")
    owned = user.owned_clubs.filter(demo_sandbox__isnull=True).count()
    limit = plans.LIMITS[plan]["clubs"]
    if limit is not None and owned > limit:
        messages.warning(
            request,
            f"They own {owned} clubs, more than the {plans.PLAN_NAMES[plan]} plan allows. "
            "Nothing was removed.",
        )
    url = reverse("site_accounts")
    q = form.cleaned_data["q"].strip()
    if q:
        url += "?" + urlencode({"q": q})
    return redirect(url)
