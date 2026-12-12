def unsubscribe_link(self, url: str) -> str:
        # Use the new styled link to match character sheet design
        return f'<a href="{url}" class="wm-email-button" style="display:inline-block;padding:8px 16px;background:#2b2622;color:#fbf8f3;text-decoration:none;font-family:system-ui,Helvetica,Arial,sans-serif;font-size:14px;border-radius:6px;">Unsubscribe</a>'