from django import forms

from core.validators import validate_attachment

from .models import Category, Feedback, FeedbackReply


class FeedbackForm(forms.ModelForm):
    rating = forms.TypedChoiceField(choices=[(i, f"{i} - " + t) for i, t in
                                             [(5, "Excellent"), (4, "Good"), (3, "Okay"), (2, "Poor"), (1, "Very poor")]],
                                    coerce=int, widget=forms.RadioSelect)

    class Meta:
        model = Feedback
        fields = ["subject", "category", "feedback_type", "rating", "description", "attachment"]
        widgets = {"description": forms.Textarea(attrs={"rows": 6}), "attachment": forms.ClearableFileInput()}
        help_texts = {"attachment": "Optional. PDF, PNG, JPG, WEBP or TXT, up to 2 MB."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.filter(is_active=True)
        self.fields["category"].empty_label = "Select a category"

    def clean_subject(self):
        s = " ".join(self.cleaned_data["subject"].split())
        if len(s) < 5:
            raise forms.ValidationError("Subject must be at least 5 characters.")
        return s

    def clean_description(self):
        d = self.cleaned_data["description"].strip()
        if len(d) < 20:
            raise forms.ValidationError("Please describe your feedback in at least 20 characters.")
        return d

    def clean_attachment(self):
        f = self.cleaned_data.get("attachment")
        if f and hasattr(f, "size"):
            validate_attachment(f)  # real-content check on a new upload
        return f


class ReplyForm(forms.ModelForm):
    class Meta:
        model = FeedbackReply
        fields = ["message"]
        widgets = {"message": forms.Textarea(attrs={"rows": 5})}

    def clean_message(self):
        m = self.cleaned_data["message"].strip()
        if len(m) < 5:
            raise forms.ValidationError("Reply is too short.")
        return m


class StatusForm(forms.Form):
    status = forms.ChoiceField(choices=Feedback.Status.choices)


class PriorityForm(forms.Form):
    priority = forms.ChoiceField(choices=Feedback.Priority.choices)


class AdminFeedbackEditForm(forms.ModelForm):
    class Meta:
        model = Feedback
        fields = ["subject", "category", "feedback_type", "rating", "description"]
        widgets = {"description": forms.Textarea(attrs={"rows": 6})}
