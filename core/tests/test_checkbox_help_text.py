import pytest
from django import forms
from django.template.loader import render_to_string


class FlagForm(forms.Form):
    flag = forms.BooleanField(required=False, help_text="Help")


@pytest.mark.story("U663")
def test_checkbox_help_text_has_id_that_describedby_names():
    html = render_to_string("forms/field.html", {"field": FlagForm()["flag"]})
    assert 'class="form-text" id="id_flag_helptext"' in html
    assert 'aria-describedby="id_flag_helptext"' in html


@pytest.mark.story("U663")
def test_checkbox_help_text_without_auto_id_has_no_id():
    html = render_to_string("forms/field.html", {"field": FlagForm(auto_id=False)["flag"]})
    assert "_helptext" not in html
    assert 'class="form-text"' in html
