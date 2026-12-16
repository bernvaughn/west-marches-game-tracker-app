from django.conf import settings
from django.db import models


class UsedFormToken(models.Model):
    """A one-time form token a person already used. See ``core.once``."""

    token = models.CharField(max_length=64)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    created = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "token"], name="core_usedformtoken_user_token_uniq"
            )
        ]

    def __str__(self):
        return f"form token used by user {self.user_id}"
