from contextlib import redirect_stdout
from io import StringIO

from django.contrib.gis.geos import Point
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models import JSONField, Value
from django.test import TransactionTestCase

from map.migration_test_utils import rewind_empty_damage_schema
from map.model_parameters import canonical_parameter_key
from map.models import ModelParameterSet


class ParameterStorageMigrationTests(TransactionTestCase):
    before = [("map", "0038_remove_expected_damage_protection_standard")]
    after = [("map", "0039_model_parameter_set_jsonb")]

    def migrate(self, target):
        executor = MigrationExecutor(connection)
        executor.migrate(target)
        return executor.loader.project_state(target).apps

    def setUp(self):
        executor = MigrationExecutor(connection)
        self.addCleanup(self.migrate, executor.loader.graph.leaf_nodes())
        rewind_empty_damage_schema(executor, self.before)
        self.legacy = executor.loader.project_state(self.before).apps

    def test_round_trip_preserves_parameters_and_result_references(self):
        parameters = {"gwl": 2.0, "epoch": None, "config": {"members": ["2", 2, True]}}
        ParameterSet = self.legacy.get_model("map", "ModelParameterSet")
        damage_parameters = ParameterSet.objects.create(
            model_type="damages_expected", canonical_key=canonical_parameter_key(parameters),
        )
        for name, value in parameters.items():
            damage_parameters.parameters.create(
                name=name, value=Value(None, output_field=JSONField()) if value is None else value,
            )
        empty = ParameterSet.objects.create(model_type="adaptation", canonical_key="{}")
        identity = self.legacy.get_model("map", "LayerIdentity").objects.create(
            id="roads", kind="feature",
        )
        layer = self.legacy.get_model("map", "FeatureLayer").objects.create(
            identity=identity, sector="transport", subsector="road", asset_type="edge",
        )
        feature = self.legacy.get_model("map", "Feature").objects.create(
            layer=layer, string_id="road", properties={}, geom=Point(0, 0, srid=4326),
        )
        hazard = self.legacy.get_model("map", "Hazard").objects.create(code="flood")
        scenario = self.legacy.get_model("map", "HazardScenario").objects.create(
            hazard=hazard, parameter_set=damage_parameters,
        )
        damages = self.legacy.get_model("map", "DamagesExpected").objects.create(
            scenario=scenario, feature=feature, ead_mean=42,
        )
        self.addCleanup(self.legacy.get_model("map", "DamagesExpected").objects.filter(id=damages.id).delete)
        adaptation = self.legacy.get_model("map", "AdaptationCostBenefit").objects.create(
            parameter_set=empty, feature=feature, hazard="flood", adaptation_name="wall",
            adaptation_protection_level=50,
        )

        progress = StringIO()
        with redirect_stdout(progress):
            migrated = self.migrate(self.after)
        self.assertEqual(progress.getvalue().splitlines(), [
            "[map.0039] Locking model_parameter for backfill",
            "[map.0039] Backfilling JSONB parameter sets",
            "[map.0039] Backfilled 2 parameter sets. Checking canonical keys",
            "[map.0039] Validated 2 parameter sets",
        ])
        self.assertNotIn("model_parameter", connection.introspection.table_names())
        self.assertEqual(ModelParameterSet.objects.get(pk=damage_parameters.pk).parameters, parameters)
        self.assertEqual(ModelParameterSet.objects.get(pk=empty.pk).parameters, {})
        self.assertEqual(
            migrated.get_model("map", "HazardScenario").objects.get(pk=scenario.pk).parameter_set_id,
            damage_parameters.pk,
        )
        result = migrated.get_model("map", "DamagesExpected").objects.get(id=damages.id)
        self.assertEqual((result.pk, result.ead_mean), (damages.pk, 42))
        result = migrated.get_model("map", "AdaptationCostBenefit").objects.get(id=adaptation.id)
        self.assertEqual(result.pk, adaptation.pk)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ModelParameterSet.objects.filter(pk=empty.pk).update(parameters=[])
        created = ModelParameterSet.for_values("damages_rp", {"rp_assumption": None})

        self.migrate(self.before)
        self.assertEqual(dict(damage_parameters.parameters.values_list("name", "value")), parameters)
        self.assertFalse(empty.parameters.exists())
        self.assertEqual(
            dict(ParameterSet.objects.get(pk=created.pk).parameters.values_list("name", "value")),
            {"rp_assumption": None},
        )

    def test_rekeys_legacy_sets_with_large_float_parameters(self):
        rounded = int(1e23)
        decimal = 10**23
        parameter_sets = self.legacy.get_model("map", "ModelParameterSet").objects
        first = parameter_sets.create(
            model_type="damages_expected", canonical_key=f'{{"coefficients":[{rounded},{rounded}]}}',
        )
        first.parameters.create(name="coefficients", value=[1e23, rounded])
        # The first set's corrected key is still held by this second set.
        second = parameter_sets.create(
            model_type="damages_expected", canonical_key=f'{{"coefficients":[{decimal},{rounded}]}}',
        )
        second.parameters.create(name="coefficients", value=[decimal, 1e23])

        self.migrate(self.after)
        migrated_first = ModelParameterSet.for_values("damages_expected", {"coefficients": [1e23, rounded]})
        self.assertEqual(migrated_first.pk, first.pk)
        self.assertEqual(migrated_first.parameters, {"coefficients": [decimal, rounded]})
        migrated_second = ModelParameterSet.for_values("damages_expected", {"coefficients": [decimal, 1e23]})
        self.assertEqual(migrated_second.pk, second.pk)
        self.assertEqual(migrated_second.parameters, {"coefficients": [decimal, decimal]})

        self.migrate(self.before)
        first.refresh_from_db()
        self.assertEqual(first.canonical_key, migrated_first.canonical_key)
        self.assertEqual(first.parameters.get(name="coefficients").value, [decimal, rounded])

    def test_key_repair_rejects_duplicate_sets(self):
        parameter_sets = self.legacy.get_model("map", "ModelParameterSet").objects
        legacy = parameter_sets.create(
            model_type="damages_expected", canonical_key='{"coefficient":99999999999999991611392}',
        )
        legacy.parameters.create(name="coefficient", value=1e23)
        existing = parameter_sets.create(
            model_type="damages_expected", canonical_key='{"coefficient":100000000000000000000000}',
        )
        existing.parameters.create(name="coefficient", value=10**23)
        self.addCleanup(existing.delete)
        with self.assertRaisesMessage(RuntimeError, f"Model parameter sets {legacy.pk} and {existing.pk} share a canonical key"):
            self.migrate(self.after)
        self.assertEqual(parameter_sets.get(pk=legacy.pk).canonical_key, legacy.canonical_key)
        self.assertEqual(parameter_sets.get(pk=existing.pk).canonical_key, existing.canonical_key)

    def test_repairs_keys_written_after_the_original_jsonb_migration(self):
        self.migrate(self.after)
        parameter_set = ModelParameterSet.objects.create(
            model_type="damages_expected",
            canonical_key='{"coefficient":99999999999999991611392}',
            parameters={"coefficient": 1e23},
        )

        self.migrate([("map", "0040_repair_large_parameter_keys")])
        reused = ModelParameterSet.for_values("damages_expected", {"coefficient": 1e23})
        self.assertEqual(reused.pk, parameter_set.pk)
        self.assertEqual(reused.canonical_key, '{"coefficient":100000000000000000000000}')
        self.assertEqual(reused.parameters, {"coefficient": 10**23})

    def test_mismatch_rolls_back_and_can_be_retried(self):
        parameter_set = self.legacy.get_model("map", "ModelParameterSet").objects.create(
            model_type="damages_expected", canonical_key='{"gwl":2}',
        )
        parameter = parameter_set.parameters.create(name="gwl", value=3)
        try:
            with self.assertRaisesMessage(RuntimeError, f"Sample parameter-set IDs are [{parameter_set.pk}]"):
                self.migrate(self.after)
            parameter.refresh_from_db()
            self.assertEqual(parameter.value, 3)
            with connection.cursor() as cursor:
                columns = connection.introspection.get_table_description(cursor, "model_parameter_set")
            self.assertNotIn("parameters", {column.name for column in columns})
        finally:
            parameter.value = 2
            parameter.save(update_fields=["value"])
        self.migrate(self.after)
        self.assertEqual(ModelParameterSet.objects.get(pk=parameter_set.pk).parameters, {"gwl": 2})
