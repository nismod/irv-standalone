from contextlib import contextmanager
from threading import Event, Thread
from time import monotonic

import django.db.models.deletion
from django.db import migrations, models


DAMAGE_TABLES = (
    ("damages_expected", "protection_standard"),
    ("damages_rp", "rp"),
)
PROGRESS_INTERVAL = 30


def report(message):
    print(f"[map.0037] {message}", flush=True)


@contextmanager
def report_while_running(action):
    started = monotonic()
    finished = Event()

    def report_elapsed():
        while not finished.wait(PROGRESS_INTERVAL):
            report(f"{action} still running ({monotonic() - started:,.0f}s elapsed)")

    # Keep reporting while PostgreSQL runs a statement or waits for a lock.
    # The reporter never uses the database connection.
    reporter = Thread(target=report_elapsed, daemon=True)
    reporter.start()
    try:
        yield
    finally:
        finished.set()
        reporter.join()


def backfill_domain_layers(apps, schema_editor):
    report("Registering existing hazard and exposure layers")
    Hazard = apps.get_model("map", "Hazard")
    ExposureLayer = apps.get_model("map", "ExposureLayer")
    RasterLayer = apps.get_model("map", "RasterLayer")
    LayerIdentity = apps.get_model("map", "LayerIdentity")
    InfrastructureTree = apps.get_model("map", "InfrastructureTree")
    alias = schema_editor.connection.alias

    hazard_rasters = RasterLayer.objects.using(alias).filter(identity__dataset__group__iexact="hazards")
    Hazard.objects.using(alias).bulk_create([
        Hazard(code=layer_id, presentation_id=layer_id)
        for layer_id in hazard_rasters.values_list("pk", flat=True)
    ])

    exposure_ids = set(InfrastructureTree._base_manager.using(alias).exclude(
        feature_layer_id=None,
    ).values_list("feature_layer_id", flat=True))
    exposure_ids.update(LayerIdentity.objects.using(alias).filter(
        models.Q(dataset__group__iexact="infrastructure") | models.Q(dataset__group__iexact="exposure"),
    ).filter(
        models.Q(featurelayer__isnull=False) | models.Q(rasterlayer__isnull=False),
    ).values_list("pk", flat=True))
    ExposureLayer.objects.using(alias).bulk_create([
        ExposureLayer(code=layer_id, presentation_id=layer_id) for layer_id in sorted(exposure_ids)
    ])


def install_damage_keys(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        report("Finding hazard codes in existing results")
        cursor.execute("""
            INSERT INTO map_hazard (code)
            SELECT hazard FROM damages_expected
            UNION SELECT hazard FROM damages_rp
            UNION SELECT hazard FROM adaptation_cost_benefit
            ON CONFLICT (code) DO NOTHING
        """)
        report(f"Registered {cursor.rowcount:,} additional hazard codes. Finding damage scenarios")
        cursor.execute("""
            INSERT INTO map_hazardscenario (hazard_id, parameter_set_id)
            SELECT hazard, parameter_set_id FROM damages_expected
            UNION SELECT hazard, parameter_set_id FROM damages_rp
        """)
        report(f"Created {cursor.rowcount:,} hazard scenarios")
        for table, _ in DAMAGE_TABLES:
            report(f"{table}: Backfilling scenario references")
            cursor.execute(f"""
                UPDATE {table} AS result SET scenario_id = scenario.id
                FROM map_hazardscenario AS scenario
                WHERE scenario.hazard_id = result.hazard
                    AND scenario.parameter_set_id = result.parameter_set_id
            """)
            report(f"{table}: Backfilled {cursor.rowcount:,} rows")

        # Validate queued FK events before altering the result tables in this transaction.
        report("Validating scenario foreign keys")
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        for table, dimension in DAMAGE_TABLES:
            report(f"{table}: Rebuilding the primary key")
            cursor.execute(f"""
                ALTER TABLE {table}
                    ALTER COLUMN scenario_id SET NOT NULL,
                    DROP CONSTRAINT {table}_pkey,
                    DROP COLUMN hazard,
                    DROP COLUMN parameter_set_id,
                    ADD PRIMARY KEY (scenario_id, feature_id, {dimension})
            """)
        report("Building the expected damage scenario index")


def restore_damage_keys(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        for table, dimension in DAMAGE_TABLES:
            report(f"{table}: Restoring legacy columns and the primary key")
            cursor.execute(f"""
                ALTER TABLE {table} ADD COLUMN hazard varchar(8), ADD COLUMN parameter_set_id bigint;
                UPDATE {table} AS result
                    SET hazard = scenario.hazard_id, parameter_set_id = scenario.parameter_set_id
                    FROM map_hazardscenario AS scenario
                    WHERE scenario.id = result.scenario_id;
                ALTER TABLE {table} DROP CONSTRAINT {table}_pkey;
                ALTER TABLE {table}
                    ALTER COLUMN hazard SET NOT NULL,
                    ALTER COLUMN parameter_set_id SET NOT NULL,
                    ALTER COLUMN scenario_id DROP NOT NULL,
                    ADD PRIMARY KEY (parameter_set_id, feature_id, hazard, {dimension}),
                    ADD FOREIGN KEY (parameter_set_id) REFERENCES model_parameter_set (id)
                        DEFERRABLE INITIALLY DEFERRED;
            """)


class Migration(migrations.Migration):
    dependencies = [("map", "0036_rename_infrastructurenode_infrastructuretree")]

    def apply(self, project_state, schema_editor, collect_sql=False):
        if collect_sql:
            return super().apply(project_state, schema_editor, collect_sql=True)
        with report_while_running("Upgrade"):
            return super().apply(project_state, schema_editor)

    def unapply(self, project_state, schema_editor, collect_sql=False):
        if collect_sql:
            return super().unapply(project_state, schema_editor, collect_sql=True)
        with report_while_running("Rollback"):
            return super().unapply(project_state, schema_editor)

    operations = [
        migrations.CreateModel(
            name="Hazard",
            fields=[
                ("code", models.CharField(primary_key=True, serialize=False)),
                ("presentation", models.OneToOneField(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                    related_name="hazard", to="map.layeridentity",
                )),
            ],
        ),
        migrations.CreateModel(
            name="ExposureLayer",
            fields=[
                ("code", models.CharField(primary_key=True, serialize=False)),
                ("presentation", models.OneToOneField(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                    related_name="exposure_layer", to="map.layeridentity",
                )),
            ],
        ),
        migrations.CreateModel(
            name="HazardScenario",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("hazard", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name="scenarios", to="map.hazard",
                )),
                ("parameter_set", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="hazard_scenarios", to="map.modelparameterset",
                )),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=("hazard", "parameter_set"), name="unique_hazard_scenario"),
            ]},
        ),
        migrations.RunPython(backfill_domain_layers, migrations.RunPython.noop),
        migrations.AddField(
            model_name="damagesexpected", name="scenario",
            field=models.ForeignKey(
                db_index=False, null=True, on_delete=django.db.models.deletion.PROTECT, to="map.hazardscenario",
            ),
        ),
        migrations.AddField(
            model_name="damagesrp", name="scenario",
            field=models.ForeignKey(
                db_index=False, null=True, on_delete=django.db.models.deletion.PROTECT, to="map.hazardscenario",
            ),
        ),
        migrations.RemoveIndex(model_name="damagesexpected", name="damages_expected_scenario_idx"),
        # Django does not alter an existing composite primary key in the database.
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunPython(install_damage_keys, restore_damage_keys)],
            state_operations=[
                migrations.AlterField(
                    model_name="damagesexpected", name="pk",
                    field=models.CompositePrimaryKey(
                        "scenario_id", "feature_id", "protection_standard",
                        blank=True, editable=False, primary_key=True, serialize=False,
                    ),
                ),
                migrations.AlterField(
                    model_name="damagesrp", name="pk",
                    field=models.CompositePrimaryKey(
                        "scenario_id", "feature_id", "rp",
                        blank=True, editable=False, primary_key=True, serialize=False,
                    ),
                ),
                migrations.RemoveField(model_name="damagesexpected", name="hazard"),
                migrations.RemoveField(model_name="damagesexpected", name="parameter_set"),
                migrations.RemoveField(model_name="damagesrp", name="hazard"),
                migrations.RemoveField(model_name="damagesrp", name="parameter_set"),
                migrations.AlterField(
                    model_name="damagesexpected", name="scenario",
                    field=models.ForeignKey(
                        db_index=False, on_delete=django.db.models.deletion.PROTECT, to="map.hazardscenario",
                    ),
                ),
                migrations.AlterField(
                    model_name="damagesrp", name="scenario",
                    field=models.ForeignKey(
                        db_index=False, on_delete=django.db.models.deletion.PROTECT, to="map.hazardscenario",
                    ),
                ),
            ],
        ),
        migrations.AddIndex(
            model_name="damagesexpected",
            index=models.Index(
                fields=["scenario", "protection_standard", "feature"], name="damage_expected_scenario_idx",
            ),
        ),
    ]
