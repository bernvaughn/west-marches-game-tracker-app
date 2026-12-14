"""Pre-issue edit view: GM or admin only.

Opening the page creates the draft pre issue. The page renders the selected
document as it will print, with keep/drop controls for quest and shop
suggestions and a form for custom lines. A published issue redirects to the
correction page.
"""

from django.db import transaction
from django.http import HttpResponse, HttpResponseRedirect
from django.template import Template
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from accounts.permissions import admin_or_gm_required
from accounts.scoping import club_get_object_or_404
from play_sessions.models import PlaySession

from ..access import get_or_create_draft, newsletter_available_decorator
from ..document import display_document
from ..models import NewsletterIssue
from ..pre_content import suggestions

MAX_CUSTOM_LINES = 20
MAX_CUSTOM_LINE_LENGTH = 300

PAGE = """{% extends "base.html" %}
{% block title %}Pre-session newsletter - {{ session.title }}{% endblock %}
{% block content %}
<h1>Pre-session newsletter</h1>
<p>Draft pre-session issue for <strong>{{ session.title }}</strong>.</p>

<div class="mb-3">
    <a href="{{ preview_url }}" class="btn btn-secondary">Preview</a>
    <a href="{{ issue_url }}" class="btn btn-secondary ms-2">Review and publish</a>
</div>

{% for sec in sections %}
<section class="wm-section" id="section-{{ sec.key }}">
  <h2>{{ sec.heading }}</h2>
  {% if sec.items %}
  <ul>
    {% for it in sec.items %}
    <li>{{ it.title }}{% if it.detail %}: {{ it.detail }}{% endif %}</li>
    {% endfor %}
  </ul>
  {% else %}
  <p>No entries.</p>
  {% endif %}
</section>
{% endfor %}

<section class="wm-section" id="suggestions">
  <h2>Keep or drop suggestions</h2>
  {% if suggestions %}
  <ul>
    {% for s in suggestions %}
    <li>
      {{ s.title }}{% if s.detail %}: {{ s.detail }}{% endif %}
      <form method="post" action="{{ edit_url }}">
        {% csrf_token %}
        <input type="hidden" name="key" value="{{ s.key }}">
        {% if s.dropped %}
        <button type="submit" name="action" value="keep"
                class="btn btn-outline-secondary">Keep</button>
        {% else %}
        <button type="submit" name="action" value="drop"
                class="btn btn-outline-secondary">Drop</button>
        {% endif %}
      </form>
    </li>
    {% endfor %}
  </ul>
  {% else %}
  <p>No suggestions.</p>
  {% endif %}
</section>

<section class="wm-section" id="custom-lines">
  <h2>From the GM</h2>
  {% if custom %}
  <ul>
    {% for entry in custom %}
    <li>{{ entry.text }}</li>
    {% endfor %}
  </ul>
  {% endif %}
  <form method="post" action="{{ edit_url }}">
    {% csrf_token %}
    <label for="custom_text">Add custom lines (one per line, max 20 lines,
         300 characters each)</label>
    <textarea name="custom_text" id="custom_text" rows="4">{{ custom_text }}</textarea>
    {% if error %}<p class="text-danger">{{ error }}</p>{% endif %}
    <button type="submit" name="action" value="add_custom"
            class="btn btn-primary">Add lines</button>
  </form>
</section>
{% endblock %}
"""


def _edit_url(request, session):
    return reverse(
        "newsletter:pre_edit",
        kwargs={"club_slug": request.club.slug, "session_pk": session.pk},
    )


def _correct_url(request, issue):
    return reverse("newsletter:correct", kwargs={"club_slug": request.club.slug, "pk": issue.pk})


def _preview_url(request, issue):
    return reverse("newsletter:preview", kwargs={"club_slug": request.club.slug, "pk": issue.pk})


def _issue_url(request, issue):
    return reverse("newsletter:issue", kwargs={"club_slug": request.club.slug, "pk": issue.pk})


def _highest_custom_id(custom):
    """Return the highest numeric custom-line id in use, or 0."""
    highest = 0
    for entry in custom:
        try:
            highest = max(highest, int(entry.get("id", "")))
        except (TypeError, ValueError):
            continue
    return highest


def _valid_suggestion_keys(issue):
    return {it["key"] for group in suggestions(issue).values() for it in group}


def _render(request, session, issue, error=None, custom_text=""):
    """Render the editor page with the selected document and the controls."""
    document = display_document(issue)
    dropped = set((issue.selection or {}).get("dropped", []))
    suggestion_controls = []
    for group in suggestions(issue).values():
        for it in group:
            entry = dict(it)
            entry["dropped"] = it["key"] in dropped
            suggestion_controls.append(entry)
    context = {
        "session": session,
        "issue": issue,
        "sections": document.get("sections", []),
        "suggestions": suggestion_controls,
        "custom": (issue.selection or {}).get("custom", []),
        "custom_text": custom_text,
        "error": error,
        "edit_url": _edit_url(request, session),
        "preview_url": _preview_url(request, issue),
        "issue_url": _issue_url(request, issue),
    }
    from django.template import RequestContext

    template = Template(PAGE)
    return HttpResponse(template.render(RequestContext(request, context)))


@admin_or_gm_required
@newsletter_available_decorator
@require_http_methods(["GET", "POST"])
def pre_edit(request, session_pk, club_slug=None):
    """Edit the draft pre issue for a session; create it on first open."""
    session = club_get_object_or_404(request, PlaySession, pk=session_pk, cancelled=False)
    issue, _created = get_or_create_draft(session, NewsletterIssue.Kind.PRE)
    if issue.status == NewsletterIssue.Status.PUBLISHED:
        return HttpResponseRedirect(_correct_url(request, issue))

    error = None
    custom_text = ""
    if request.method == "POST":
        action = request.POST.get("action", "")
        with transaction.atomic():
            locked = NewsletterIssue.objects.select_for_update().get(pk=issue.pk)
            if locked.status == NewsletterIssue.Status.PUBLISHED:
                return HttpResponseRedirect(_correct_url(request, locked))
            selection = dict(locked.selection or {})
            if action in ("keep", "drop"):
                key = request.POST.get("key", "")
                if key in _valid_suggestion_keys(locked):
                    dropped = list(selection.get("dropped", []))
                    if action == "drop" and key not in dropped:
                        dropped.append(key)
                    elif action == "keep" and key in dropped:
                        dropped.remove(key)
                    selection["dropped"] = dropped
                    locked.selection = selection
                    locked.save(update_fields=["selection", "updated"])
            elif action == "add_custom":
                text = request.POST.get("custom_text", "")
                lines = [line.strip() for line in text.splitlines() if line.strip()]
                custom = list(selection.get("custom", []))
                if any(len(line) > MAX_CUSTOM_LINE_LENGTH for line in lines):
                    error = f"Custom lines are limited to {MAX_CUSTOM_LINE_LENGTH} characters."
                    custom_text = text
                elif len(custom) + len(lines) > MAX_CUSTOM_LINES:
                    error = f"An issue can hold at most {MAX_CUSTOM_LINES} custom lines."
                    custom_text = text
                else:
                    next_id = _highest_custom_id(custom)
                    for line in lines:
                        next_id += 1
                        custom.append({"id": str(next_id), "text": line})
                    selection["custom"] = custom
                    locked.selection = selection
                    locked.save(update_fields=["selection", "updated"])
        if error is None:
            return HttpResponseRedirect(_edit_url(request, session))
        issue = locked

    return _render(request, session, issue, error=error, custom_text=custom_text)
