from django.db import migrations


def close_registration(apps, schema_editor):
    """Fall 2026 is over: switch the home page to the results view."""
    ContestSettings = apps.get_model("core", "ContestSettings")
    settings, _ = ContestSettings.objects.get_or_create(pk=1)
    settings.is_registration_open = False
    settings.save(update_fields=["is_registration_open"])


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0017_contestsettings_home_texts"),
    ]

    operations = [
        migrations.RunPython(close_registration, migrations.RunPython.noop),
    ]
