from django.db import migrations, models
from django.db.models.lookups import Exact

from map.model_parameters import canonical_parameter_key


def backfill_parameters(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        print("[map.0039] Locking model_parameter for backfill", flush=True)
        cursor.execute("LOCK TABLE model_parameter IN SHARE ROW EXCLUSIVE MODE")
        print("[map.0039] Backfilling JSONB parameter sets", flush=True)
        cursor.execute("""
            WITH documents AS (
                SELECT parameter_set_id, jsonb_object_agg(name, value) AS parameters
                FROM model_parameter
                GROUP BY parameter_set_id
            )
            UPDATE model_parameter_set AS target
            SET parameters = COALESCE(documents.parameters, '{}'::jsonb)
            FROM model_parameter_set AS source
            LEFT JOIN documents ON documents.parameter_set_id = source.id
            WHERE target.id = source.id
        """)
        parameter_set_count = cursor.rowcount

    print(f"[map.0039] Backfilled {parameter_set_count:,} parameter sets. Checking canonical keys", flush=True)
    ParameterSet = apps.get_model("map", "ModelParameterSet")
    parameter_sets = ParameterSet.objects.using(schema_editor.connection.alias).order_by("pk")
    mismatch_count = 0
    sample_ids = []
    for pk, canonical_key, parameters in parameter_sets.values_list("pk", "canonical_key", "parameters").iterator():
        if canonical_parameter_key(parameters) != canonical_key:
            mismatch_count += 1
            if len(sample_ids) < 10:
                sample_ids.append(pk)
    if mismatch_count:
        raise RuntimeError(
            f"Found {mismatch_count} model parameter sets whose values disagree with their canonical keys. "
            f"Sample parameter-set IDs are {sample_ids}. Resolve these mismatches before migrating."
        )
    print(f"[map.0039] Validated {parameter_set_count:,} parameter sets", flush=True)


def restore_parameter_rows(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("""
            INSERT INTO model_parameter (parameter_set_id, name, value)
            SELECT parameter_set.id, item.key, item.value
            FROM model_parameter_set AS parameter_set
            CROSS JOIN LATERAL jsonb_each(parameter_set.parameters) AS item
        """)
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")


class Migration(migrations.Migration):
    dependencies = [("map", "0038_remove_expected_damage_protection_standard")]

    operations = [
        migrations.AddField(
            model_name="modelparameterset",
            name="parameters",
            field=models.JSONField(null=True),
        ),
        migrations.RunPython(backfill_parameters, restore_parameter_rows),
        migrations.AlterField(
            model_name="modelparameterset",
            name="parameters",
            field=models.JSONField(),
        ),
        migrations.AddConstraint(
            model_name="modelparameterset",
            constraint=models.CheckConstraint(
                condition=Exact(
                    models.Func("parameters", function="jsonb_typeof", output_field=models.CharField()),
                    models.Value("object"),
                ),
                name="model_parameter_set_parameters_object",
            ),
        ),
        migrations.DeleteModel(name="ModelParameter"),
    ]
