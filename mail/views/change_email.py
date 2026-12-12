context["detail_rows"] = detail_rows
    return render_email("email_change", "email_change_confirm", context, context.get("club"))