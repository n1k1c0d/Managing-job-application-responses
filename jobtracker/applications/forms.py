from django import forms
from django.core.validators import URLValidator

from .models import JobApplication


class JobApplicationForm(forms.ModelForm):
    vacancy_url = forms.URLField(
        label="Ссылка на вакансию",
        required=False,
        max_length=500,
        assume_scheme="https",
        validators=[URLValidator(schemes=["http", "https"])],
    )

    class Meta:
        model = JobApplication
        fields = (
            "title",
            "company",
            "vacancy_url",
            "status",
            "salary",
            "notes",
            "applied_at",
            "interview_at",
            "follow_up_at",
        )
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4}),
            "applied_at": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "interview_at": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M:%S", attrs={"type": "datetime-local", "step": 1}
            ),
            "follow_up_at": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        }
