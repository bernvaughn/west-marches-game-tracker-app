import hashlib

from oauth2_provider.settings import oauth2_settings
from django.db import migrations


def clear_plaintext_tokens(apps, schema_editor):
    """Blank the stored token text. Lookups use token_checksum, which stays."""
    for name in (oauth2_settings.ACCESS_TOKEN_MODEL, oauth2_settings.REFRESH_TOKEN_MODEL):
        model = apps.get_model(*name.split("."))
        for row in model.objects.filter(token_checksum="").exclude(token=""):
            row.token_checksum = hashlib.sha256(row.token.encode()).hexdigest()
            row.save(update_fields=["token_checksum"])
        model.objects.exclude(token="").update(token="")


class Migration(migrations.Migration):
    dependencies = [
        ("agent_access", "0011_proposeditem_tags"),
        ("oauth2_provider", "0022_refreshtoken_token_family_index"),
    ]

    operations = [migrations.RunPython(clear_plaintext_tokens, migrations.RunPython.noop)]
