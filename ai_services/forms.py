from django import forms

from feedback.models import Category


class RangeForm(forms.Form):
    """Choose which feedback an AI tool should look at (last N days, optional category)."""
    days = forms.TypedChoiceField(choices=[(7, "Last 7 days"), (30, "Last 30 days"), (90, "Last 90 days"), (365, "Last year")],
                                  coerce=int, initial=30)
    category = forms.ModelChoiceField(queryset=Category.objects.all(), required=False, empty_label="All categories")


class QuestionForm(forms.Form):
    question = forms.CharField(max_length=300, widget=forms.TextInput(attrs={"placeholder": "e.g. What are the most common customer complaints?"}))
