"""Newsletter issue admin: view-only. Drafts can be deleted; published issues are history.

Publishing freezes content and can send email (U301, U306), so an admin edit
would bypass that. A site admin can delete a draft issue but not a published
one.
"""

from django.contrib import admin

from newsletter.models import NewsletterIssue


@admin.register(NewsletterIssue)
class NewsletterIssueAdmin(admin.ModelAdmin):
    list_display = ["session", "kind", "status", "club", "published_at", "emailed_at", "created"]
    list_filter = ["club", "kind", "status"]
    search_fields = ["session__title", "club__name"]
    list_select_related = ["club", "session"]
    date_hierarchy = "created"
    ordering = ["-created"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.status != NewsletterIssue.Status.DRAFT:
            return False
        return super().has_delete_permission(request, obj)
