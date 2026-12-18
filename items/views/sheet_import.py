"""Item catalogue CSV import: upload, preview and confirm (club admin only)."""

from django import forms
from django.contrib import messages
from django.core import signing
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.permissions import club_admin_required, is_club_admin
from accounts.plan_limits import LimitReached

from .. import sheet_import

EXPIRED = "The preview expired or was changed. Upload the file again."
MAX_AGE = 86400


class ImportForm(forms.Form):
    file = forms.FileField(
        label="CSV file", widget=forms.ClearableFileInput(attrs={"accept": ".csv,text/csv"})
    )

    def clean_file(self):
        return sheet_import.read_upload(self.cleaned_data["file"])


def header_link(request, filters):
    """Return {"url", "label", "icon"?} for the admin header, or None."""
    if not is_club_admin(request.user, request.club):
        return None
    return {
        "url": reverse("items:sheet_import_csv", args=[request.club.slug]),
        "label": "Import CSV",
        "icon": "upload",
    }


def _render(request, form=None, plan=None, signed="", status=200, notice=""):
    return render(
        request,
        "items/sheet/import.html",
        {
            "club": request.club,
            "form": form or ImportForm(),
            "plan": plan,
            "signed": signed,
            "notice": notice,
            "max_rows": sheet_import.MAX_ROWS,
        },
        status=status,
    )


def _plural(n, word):
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _summary(added, changed):
    parts = []
    if added:
        parts.append(f"Added {_plural(added, 'item')}")
    if changed:
        verb = "changed" if parts else "Changed"
        count = changed if parts else _plural(changed, "item")
        parts.append(f"{verb} {count}")
    return " and ".join(parts) + "."


def _confirm(request):
    club = request.club
    try:
        payload = signing.loads(
            request.POST.get("signed", ""), salt=sheet_import.SIGN_SALT, max_age=MAX_AGE
        )
        if payload.get("club") != club.pk:
            raise signing.BadSignature("other club")
        text = payload["text"]
    except (signing.BadSignature, KeyError, AttributeError):
        return _render(request, notice=EXPIRED, status=400)
    plan = sheet_import.parse_upload(club, text)
    signed = request.POST["signed"]
    if plan.ok and plan.has_work:
        try:
            added, changed = sheet_import.apply(club, plan)
        except LimitReached:
            plan = sheet_import.parse_upload(club, text)
            return _render(request, plan=plan, signed=signed, status=400)
        messages.success(request, _summary(added, changed))
        return redirect("items:index", club_slug=club.slug)
    return _render(
        request,
        plan=plan,
        signed=signed,
        status=400,
        notice="Nothing was saved. The file changed or has problems.",
    )


@club_admin_required
def sheet_import_csv(request, club_slug):
    if request.method != "POST":
        return _render(request)
    if "confirm" in request.POST:
        return _confirm(request)
    form = ImportForm(request.POST, request.FILES)
    if not form.is_valid():
        return _render(request, form=form, status=400)
    text = form.cleaned_data["file"]
    plan = sheet_import.parse_upload(request.club, text)
    signed = ""
    if not plan.file_error:
        signed = signing.dumps(
            {"club": request.club.pk, "text": text}, salt=sheet_import.SIGN_SALT, compress=True
        )
    return _render(request, plan=plan, signed=signed)
