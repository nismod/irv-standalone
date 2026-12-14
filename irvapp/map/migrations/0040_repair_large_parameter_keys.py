from importlib import import_module

from django.db import migrations


def repair_parameter_keys(apps, schema_editor):
    # Databases that already ran the original 0039 may have stored these keys.
    print("[map.0040] Checking canonical keys", flush=True)
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("LOCK TABLE model_parameter_set IN SHARE ROW EXCLUSIVE MODE")
    backfill = import_module("map.migrations.0039_model_parameter_set_jsonb")
    backfill.validate_parameter_keys(apps, schema_editor, migration_name="map.0040")


class Migration(migrations.Migration):
    dependencies = [("map", "0039_model_parameter_set_jsonb")]

    operations = [
        migrations.RunPython(repair_parameter_keys, migrations.RunPython.noop),
    ]
