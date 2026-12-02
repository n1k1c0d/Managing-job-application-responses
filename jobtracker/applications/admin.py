from django.contrib import admin
from django.db import models

from .models import JobApplication


@admin.register(JobApplication)
class JobApplicationAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "company",
        "user",
        "status",
        "salary",
        "applied_at",
        "created_at",
    )
    list_filter = ("status", "applied_at", "created_at")
    search_fields = ("title", "company", "user__username")
    readonly_fields = ("created_at", "updated_at")
    ordering = ("-created_at", "-id")
    formfield_overrides = {models.URLField: {"assume_scheme": "https"}}
