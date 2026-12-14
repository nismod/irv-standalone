import json

from django.db import migrations, models
from django.db.models.lookups import Exact

from map.model_parameters import canonical_parameter_key


def recover_legacy_integers(value, keyed_value):
    """Recognize integer keys produced by the former float conversion."""
    if isinstance(value, dict) and isinstance(keyed_value, dict):
        return {name: recover_legacy_integers(item, keyed_value.get(name)) for name, item in value.items()}
    if isinstance(value, list) and isinstance(keyed_value, list) and len(value) == len(keyed_value):
        return [recover_legacy_integers(item, keyed_item) for item, keyed_item in zip(value, keyed_value)]
    if type(value) is int and type(keyed_value) is int and value != keyed_value:
        try:
            original_float = float(keyed_value)
        except OverflowError:
            return value
        if int(original_float) == keyed_value and canonical_parameter_key(original_float) == str(value):
            return keyed_value
    return value


def matches_legacy_key(parameters, key):
    try:
        keyed_values = json.loads(key)
    except ValueError:
        return False
    return canonical_parameter_key(recover_legacy_integers(parameters, keyed_values)) == key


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
    validate_parameter_keys(apps, schema_editor, migration_name="map.0039")


def validate_parameter_keys(apps, schema_editor, *, migration_name):
    ParameterSet = apps.get_model("map", "ModelParameterSet")
    parameter_sets = ParameterSet.objects.using(schema_editor.connection.alias).order_by("pk")
    parameter_set_count = 0
    mismatch_count = 0
    sample_ids = []
    repairs = []
    sets_by_key = {}
    # During 0039 the historical model also has a reverse relation named "parameters".
    rows = parameter_sets.values_list("pk", "model_type", "canonical_key", "parameters")
    for pk, model_type, existing_key, parameters in rows.iterator():
        parameter_set_count += 1
        key = canonical_parameter_key(parameters)
        if key != existing_key:
            if not matches_legacy_key(parameters, existing_key):
                mismatch_count += 1
                if len(sample_ids) < 10:
                    sample_ids.append(pk)
                continue
            repairs.append((pk, key))
        scope = (model_type, key)
        if scope in sets_by_key:
            raise RuntimeError(
                f"Model parameter sets {sets_by_key[scope]} and {pk} share a canonical key "
                f"after normalizing parameter values for {model_type}. "
                "Resolve the duplicate sets before migrating."
            )
        sets_by_key[scope] = pk
    if mismatch_count:
        raise RuntimeError(
            f"Found {mismatch_count} model parameter sets whose values disagree with their canonical keys. "
            f"Sample parameter-set IDs are {sample_ids}. Resolve these mismatches before migrating."
        )
    if repairs:
        print(f"[{migration_name}] Correcting {len(repairs):,} legacy canonical keys", flush=True)
        # Free the old keys before assigning new ones so distinct sets can
        # move through keys stored by other sets in this batch.
        for pk, _ in repairs:
            parameter_sets.filter(pk=pk).update(canonical_key=f"map.0039:{pk}")
        for pk, key in repairs:
            parameter_sets.filter(pk=pk).update(canonical_key=key)
    print(f"[{migration_name}] Validated {parameter_set_count:,} parameter sets", flush=True)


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
