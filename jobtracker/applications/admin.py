from django.contrib import admin
from django.db import models

from .models import Application


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("position", "company", "status", "applied_on")
    list_filter = ("status", "applied_on")
    search_fields = ("position", "company")
    formfield_overrides = {models.URLField: {"assume_scheme": "https"}}
