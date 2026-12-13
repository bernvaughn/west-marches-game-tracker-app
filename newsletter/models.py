"""NewsletterIssue model: one draft or published issue per session and kind."""

from django.conf import settings
from django.db import models

from accounts.scoping import ClubScopedManager


def default_selection():
    """Default selection: nothing dropped, no custom lines."""
    return {"dropped": [], "custom": []}


class NewsletterIssue(models.Model):
    """A pre- or post-session newsletter issue for a club session."""

    club_path = "club"

    class Kind(models.TextChoices):
        PRE = "pre", "Pre"
        POST = "post", "Post"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"

    club = models.ForeignKey(
        "accounts.Club",
        on_delete=models.CASCADE,
        related_name="newsletter_issues",
    )
    session = models.ForeignKey(
        "play_sessions.PlaySession",
        on_delete=models.CASCADE,
        related_name="newsletter_issues",
    )
    kind = models.CharField(max_length=4, choices=Kind.choices)
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.DRAFT)
    selection = models.JSONField(default=default_selection, blank=True)
    frozen = models.JSONField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="published_newsletter_issues",
    )
    emailed_at = models.DateTimeField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["-created"]
        constraints = [
            models.UniqueConstraint(
                fields=["session", "kind"],
                name="unique_newsletter_issue_session_kind",
            ),
        ]

    def __str__(self):
        return f"{self.session} {self.kind} ({self.status})"
