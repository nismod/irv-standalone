from importlib import import_module
from types import SimpleNamespace

from django.contrib.gis.geos import Point
from django.db import connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

from map.migration_test_utils import rewind_empty_damage_schema


class NpvRemovalMigrationTests(TransactionTestCase):
    def test_reverse_recreates_sequence_and_forward_removes_it(self):
        before = [("map", "0034_feature_layer_style_permissions")]
        after = [("map", "0035_delete_damagesnpv")]
        self.addCleanup(
            lambda: MigrationExecutor(connection).migrate(
                MigrationExecutor(connection).loader.graph.leaf_nodes()
            )
        )
        executor = MigrationExecutor(connection)
        rewind_empty_damage_schema(executor, before)
        apps = executor.loader.project_state(before).apps
        identity = apps.get_model("map", "LayerIdentity").objects.create(
            id="npv-migration-test", kind="feature"
        )
        layer = apps.get_model("map", "FeatureLayer").objects.create(
            identity=identity, sector="transport", subsector="road", asset_type="edge"
        )
        feature = apps.get_model("map", "Feature").objects.create(
            string_id="road", layer=layer, properties={}, geom=Point(0, 0, srid=4326)
        )
        parameters = apps.get_model("map", "ModelParameterSet").objects.create(
            model_type="damages_npv", canonical_key="{}"
        )
        damage = apps.get_model("map", "DamagesNpv").objects.create(
            feature=feature, parameter_set=parameters, hazard="flood"
        )
        self.assertIsNotNone(damage.id)
        MigrationExecutor(connection).migrate(after)
        with connection.cursor() as cursor:
            cursor.execute("SELECT to_regclass('damages_npv_id_seq')")
            self.assertIsNone(cursor.fetchone()[0])
        # A second rollback verifies that reapplying removed the owned sequence.
        MigrationExecutor(connection).migrate(before)


class ParameterKeyMigrationTests(TransactionTestCase):
    def setUp(self):
        from map.models import Feature, FeatureLayer

        self.addCleanup(
            lambda: MigrationExecutor(connection).migrate(
                MigrationExecutor(connection).loader.graph.leaf_nodes()
            )
        )
        executor = MigrationExecutor(connection)
        target = [("map", "0034_feature_layer_style_permissions")]
        rewind_empty_damage_schema(executor, target)
        self.migration_apps = executor.loader.project_state(target).apps
        self.damages_expected = self.migration_apps.get_model("map", "DamagesExpected")
        self.addCleanup(self.damages_expected.objects.all().delete)
        self.parameter_sets = self.migration_apps.get_model("map", "ModelParameterSet").objects
        layer = FeatureLayer.objects.create(
            layer_name="roads", sector="transport", subsector="road", asset_type="edge"
        )
        self.feature_1 = Feature.objects.create(
            string_id="road-1", layer=layer, properties={}, geom=Point(0, 0, srid=4326)
        )

    def create_parameter_set(self, canonical_key, value):
        parameter_set = self.parameter_sets.create(model_type="damages_expected", canonical_key=canonical_key)
        parameter_set.parameters.create(name="gwl", value=value)
        return parameter_set

    def test_parameter_key_migration_merges_nonoverlapping_results(self):
        legacy = self.create_parameter_set('{"gwl":2.0}', 2.0)
        retained = self.create_parameter_set('{"gwl":2}', 2)
        result = self.damages_expected.objects.create(
            feature_id=self.feature_1.pk, parameter_set_id=legacy.pk,
            hazard="flood", protection_standard=0, ead_mean=10,
        )
        self.damages_expected.objects.create(
            feature_id=self.feature_1.pk, parameter_set_id=retained.pk,
            hazard="storm", protection_standard=0, ead_mean=20,
        )
        migration = import_module("map.migrations.0020_normalize_parameter_keys")
        migration.normalize_parameter_keys(self.migration_apps, SimpleNamespace(connection=connection))
        # Reassignment changes the composite primary key; the public ID stays stable.
        result = self.damages_expected.objects.get(id=result.id)
        self.assertEqual(result.parameter_set_id, retained.pk)
        self.assertEqual(result.ead_mean, 10)
        self.assertFalse(self.parameter_sets.filter(pk=legacy.pk).exists())
        self.assertEqual(self.damages_expected.objects.count(), 2)

    def test_parameter_key_migration_normalizes_a_single_legacy_set(self):
        legacy = self.create_parameter_set('{"gwl":2.0}', 2.0)
        migration = import_module("map.migrations.0020_normalize_parameter_keys")
        migration.normalize_parameter_keys(self.migration_apps, SimpleNamespace(connection=connection))
        self.assertEqual(self.parameter_sets.get(canonical_key='{"gwl":2}').pk, legacy.pk)

    def test_parameter_key_migration_preserves_overlapping_results(self):
        legacy = self.create_parameter_set('{"gwl":2.0}', 2.0)
        retained = self.create_parameter_set('{"gwl":2}', 2)
        self.addCleanup(self.parameter_sets.filter(pk=legacy.pk).delete)
        self.addCleanup(self.damages_expected.objects.filter(parameter_set_id=legacy.pk).delete)
        for parameter_set, damage in ((legacy, 10), (retained, 20)):
            self.damages_expected.objects.create(
                feature_id=self.feature_1.pk, parameter_set_id=parameter_set.pk,
                hazard="flood", protection_standard=0, ead_mean=damage,
            )
        migration = import_module("map.migrations.0020_normalize_parameter_keys")
        with self.assertRaisesMessage(RuntimeError, "overlapping"), transaction.atomic():
            migration.normalize_parameter_keys(self.migration_apps, SimpleNamespace(connection=connection))
        self.assertEqual(self.parameter_sets.count(), 2)
        self.assertEqual(
            list(self.damages_expected.objects.order_by("ead_mean").values_list("ead_mean", flat=True)),
            [10, 20],
        )

