from django import forms


class BuildingSelect(forms.RadioSelect):
    """Radio buttons, each with a small preview of the building."""

    template_name = "shops/widgets/radios.html"
    option_template_name = "shops/widgets/building_option.html"
