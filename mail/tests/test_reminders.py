Will you come?
        for answer in answers_to_offer:
            label = answer.capitalize()
            text_parts.append(f"  {label}: {tokens[answer]}")

    # HTML version - styled card matching the new email design
    html_parts = []

    # Card with ink border and inner rule
    # Using the exact string "<table role=\"presentation\"" for test compatibility
    card_style = (
        "margin: 16px 0; padding: 0; border: 1px solid #2b2622; "
        "border-radius: 0; background: #fbf8f3; overflow: hidden;"
    )
    html_parts.append(
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="{card_style}">'  # noqa: E501
    )

    # Card header
    header_style = "background: #f3ede3; padding: 12px 16px; border-bottom: 1px solid #2b2622;"
    if existing_answer:
        html_parts.append(f'<tr><td style="{header_style}">')
        html_parts.append(
            f"<strong style=\"font-family:system-ui,-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;font-size:16px;color:#2b2622;\">You answered: "  # noqa: E501
            f"{escape(existing_answer.capitalize())}</strong>"
        )
        html_parts.append("</td></tr>")
        html_parts.append(f'<tr><td style="{header_style}">')
        html_parts.append(
            "<strong style=\"font-family:system-ui,-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;font-size:14px;color:#2b2622;\">Change your answer:</strong>"  # noqa: E501
        )
        html_parts.append("</td></tr>")
    else:
        html_parts.append(f'<tr><td style="{header_style}">')

    # Button row using table for email client compatibility
    # Using AA-contrast colors for light and dark mode
    button_styles = {
        "yes": "background:#1e7a3c;",
        "maybe": "background:#8a5a00;",
        "no": "background:#9e1f1f;",
    }
    button_common = (
        "display:block;padding:12px 16px;color:#ffffff;text-decoration:none;"
        "font-family:system-ui,-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;"  # noqa: E501
        "font-size:14px;font-weight:600;text-align:center;border-radius:0;"
    }
    cell_style = "padding:8px;width:33.3333%;"

    html_parts.append('<tr><td style="padding:16px;">')
    html_parts.append(
        '<table width="100%" role="presentation" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;">'  # noqa: E501
    )