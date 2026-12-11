from django.db import migrations, models


def retain_undefended_results(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        print("[map.0038] Checking for assets and scenarios with only defended results", flush=True)
        cursor.execute("LOCK TABLE damages_expected IN SHARE ROW EXCLUSIVE MODE")
        cursor.execute("""
            SELECT scenario_id, feature_id, COUNT(*) OVER ()
            FROM (
                SELECT DISTINCT defended.scenario_id, defended.feature_id
                FROM damages_expected AS defended
                WHERE defended.protection_standard <> 0
                    AND NOT EXISTS (
                        SELECT 1 FROM damages_expected AS undefended
                        WHERE undefended.scenario_id = defended.scenario_id
                            AND undefended.feature_id = defended.feature_id
                            AND undefended.protection_standard = 0
                    )
            ) AS missing
            ORDER BY scenario_id, feature_id
            LIMIT 10
        """)
        missing = cursor.fetchall()
        if missing:
            sample = [(scenario_id, feature_id) for scenario_id, feature_id, _ in missing]
            raise RuntimeError(
                f"Found {missing[0][2]:,} expected-damage asset/scenario pairs without an undefended result. "
                f"Sample (scenario_id, feature_id) keys: {sample}. "
                "Import undefended results before migrating."
            )

        print("[map.0038] Removing defended expected damage rows", flush=True)
        cursor.execute("DELETE FROM damages_expected WHERE protection_standard <> 0")
        print(f"[map.0038] Removed {cursor.rowcount:,} rows. Rebuilding the expected damage key", flush=True)


class Migration(migrations.Migration):
    dependencies = [("map", "0037_domain_layers_and_hazard_scenarios")]

    operations = [
        migrations.RunPython(retain_undefended_results, migrations.RunPython.noop),
        migrations.RemoveIndex(model_name="damagesexpected", name="damage_expected_scenario_idx"),
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunSQL(
                """
                ALTER TABLE damages_expected
                    DROP CONSTRAINT damages_expected_pkey,
                    DROP COLUMN protection_standard,
                    ADD PRIMARY KEY (scenario_id, feature_id);
                """,
                """
                ALTER TABLE damages_expected ADD COLUMN protection_standard integer NOT NULL DEFAULT 0;
                ALTER TABLE damages_expected
                    DROP CONSTRAINT damages_expected_pkey,
                    ALTER COLUMN protection_standard DROP DEFAULT,
                    ADD PRIMARY KEY (scenario_id, feature_id, protection_standard);
                """,
            )],
            state_operations=[
                migrations.AlterField(
                    model_name="damagesexpected", name="pk",
                    field=models.CompositePrimaryKey(
                        "scenario_id", "feature_id", blank=True, editable=False,
                        primary_key=True, serialize=False,
                    ),
                ),
                migrations.RemoveField(model_name="damagesexpected", name="protection_standard"),
            ],
        ),
    ]
