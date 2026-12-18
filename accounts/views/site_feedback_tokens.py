from django import forms
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from agent_access.models import SiteFeedbackToken
from agent_access.site_tokens import DEFAULT_EXPIRY_DAYS, create_site_token, revoke_site_token

from ..permissions import site_admin_required


class SiteTokenForm(forms.Form):
    label = forms.CharField(max_length=100, required=True, strip=True)


@site_admin_required
@never_cache
def token_list(request):
    context = {
        "mcp_url": request.build_absolute_uri(reverse("mcp")),
        "expiry_days": DEFAULT_EXPIRY_DAYS,
    }
    if request.method == "POST":
        form = SiteTokenForm(request.POST)
        if form.is_valid():
            _token, secret = create_site_token(request.user, form.cleaned_data["label"])
            context["new_secret"] = secret
            form = SiteTokenForm()
    else:
        form = SiteTokenForm()
    context["form"] = form
    context["tokens"] = SiteFeedbackToken.objects.select_related("created_by")
    return render(request, "accounts/site_feedback_tokens/list.html", context)


@site_admin_required
@require_POST
def token_revoke(request, pk):
    token = get_object_or_404(SiteFeedbackToken, pk=pk)
    revoke_site_token(token, request.user)
    return redirect("site_feedback_tokens")
