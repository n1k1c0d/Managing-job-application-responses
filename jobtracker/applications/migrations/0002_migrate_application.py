from uuid import uuid4

import django.utils.timezone
from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.db import migrations, models


def rename_permissions(apps, schema_editor, old, new):
    permissions = (
        apps.get_model("auth", "Permission")
        .objects.using(schema_editor.connection.alias)
        .filter(
            content_type__app_label="applications", content_type__model="jobapplication"
        )
    )
    for action in ("add", "change", "delete", "view"):
        permissions.filter(codename=f"{action}_{old}").update(
            codename=f"{action}_{new}"
        )


def migrate_legacy_rows(apps, schema_editor):
    db = schema_editor.connection.alias
    rename_permissions(apps, schema_editor, "application", "jobapplication")
    rows = apps.get_model("applications", "JobApplication").objects.using(db)
    if rows.filter(user__isnull=True).exists():
        # Старые записи не содержали владельца. Администратор может назначить его позже.
        users = apps.get_model(settings.AUTH_USER_MODEL).objects.using(db)
        owner = users.create(
            username=f"legacy-{uuid4().hex[:20]}",
            is_active=False,
            password=make_password(None),
        )
        rows.filter(user__isnull=True).update(user_id=owner.pk)


def restore_permission_names(apps, schema_editor):
    rename_permissions(apps, schema_editor, "jobapplication", "application")


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("applications", "0001_initial"),
    ]

    operations = [
        migrations.RenameModel("Application", "JobApplication"),
        migrations.RenameField("jobapplication", "position", "title"),
        migrations.RenameField("jobapplication", "applied_on", "applied_at"),
        migrations.AddField(
            model_name="jobapplication",
            name="created_at",
            field=models.DateTimeField(
                "Дата создания", auto_now_add=True, default=django.utils.timezone.now
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="jobapplication",
            name="user",
            field=models.ForeignKey(
                settings.AUTH_USER_MODEL,
                on_delete=models.CASCADE,
                null=True,
                related_name="applications",
                verbose_name="Пользователь",
            ),
        ),
        migrations.RunPython(migrate_legacy_rows, restore_permission_names),
    ]
