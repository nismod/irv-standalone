from contextlib import redirect_stdout
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.gis.geos import Point
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from rest_framework.test import APIClient

from map.damage_quantiles import DAMAGE_QUANTILE_FIELDS
from map.migration_test_utils import rewind_empty_damage_schema


def restore_schema_without_damage_fixtures():
    with connection.cursor() as cursor:
        cursor.execute("DELETE FROM damages_expected")
        cursor.execute("DELETE FROM damages_rp")
    executor = MigrationExecutor(connection)
    executor.migrate(executor.loader.graph.leaf_nodes())


class HazardScenarioMigrationTests(TransactionTestCase):
    def test_existing_layers_and_results_survive_the_migration(self):
        before = [("map", "0036_rename_infrastructurenode_infrastructuretree")]
        after = [("map", "0037_domain_layers_and_hazard_scenarios")]
        executor = MigrationExecutor(connection)
        self.addCleanup(restore_schema_without_damage_fixtures)
        rewind_empty_damage_schema(executor, before)
        apps = executor.loader.project_state(before).apps
        Dataset = apps.get_model("map", "Dataset")
        LayerIdentity = apps.get_model("map", "LayerIdentity")
        RasterLayer = apps.get_model("map", "RasterLayer")
        FeatureLayer = apps.get_model("map", "FeatureLayer")
        source = apps.get_model("raster", "RasterTileSource").objects.create(keys=["type"])
        for layer_id, group in (("flood", "Hazards"), ("population", "exposure")):
            dataset = Dataset.objects.create(id=group, group=group, label=group)
            identity = LayerIdentity.objects.create(id=layer_id, kind="raster", dataset=dataset)
            RasterLayer.objects.create(identity=identity, tile_source=source, label=layer_id, quantity="", unit="",
                                       stacking_order=0, display_order=0)
        dataset = Dataset.objects.create(id="assets", group="assets", label="Assets")
        roads = FeatureLayer.objects.create(
            identity=LayerIdentity.objects.create(id="roads", kind="feature", dataset=dataset),
            sector="transport", subsector="road", asset_type="edge",
        )
        apps.get_model("map", "InfrastructureTree").objects.create(node_id="roads", node_name="Roads", feature_layer=roads)
        feature = apps.get_model("map", "Feature").objects.create(
            layer=roads, string_id="r1", properties={}, geom=Point(0, 0, srid=4326),
        )
        parameters = {}
        for model_type in ("damages_expected", "damages_rp", "adaptation"):
            parameter_set = apps.get_model("map", "ModelParameterSet").objects.create(
                model_type=model_type, canonical_key='{"gwl":2}',
            )
            parameter_set.parameters.create(name="gwl", value=2)
            parameters[model_type] = parameter_set
        LegacyExpected = apps.get_model("map", "DamagesExpected")
        expected = LegacyExpected.objects.create(feature=feature, hazard="flood", protection_standard=0,
                                                ead_mean=10, parameter_set=parameters["damages_expected"])
        storm = LegacyExpected.objects.create(feature=feature, hazard="storm", protection_standard=0,
                                             ead_mean=20, parameter_set=parameters["damages_expected"])
        period = apps.get_model("map", "DamagesRp").objects.create(
            feature=feature, hazard="flood", rp=100, damage_mean=30, exposure=5,
            parameter_set=parameters["damages_rp"],
        )
        adaptation = apps.get_model("map", "AdaptationCostBenefit").objects.create(
            feature=feature, hazard="surge", adaptation_name="Barrier", adaptation_protection_level=50,
            parameter_set=parameters["adaptation"],
        )

        executor = MigrationExecutor(connection)
        progress = StringIO()
        with redirect_stdout(progress):
            executor.migrate(after)
        self.assertIn("Created 3 hazard scenarios", progress.getvalue())
        self.assertIn("damages_expected: Backfilled 2 rows", progress.getvalue())
        self.assertIn("damages_rp: Backfilled 1 rows", progress.getvalue())
        self.assertIn("Building the expected damage scenario index", progress.getvalue())
        migrated = executor.loader.project_state(after).apps
        self.assertEqual(dict(migrated.get_model("map", "Hazard").objects.values_list("code", "presentation_id")), {
            "flood": "flood", "storm": None, "surge": None,
        })
        self.assertEqual(dict(migrated.get_model("map", "ExposureLayer").objects.values_list("code", "presentation_id")), {
            "population": "population", "roads": "roads",
        })
        scenarios = migrated.get_model("map", "HazardScenario").objects
        self.assertEqual(set(scenarios.filter(parameter_set_id=parameters["damages_expected"].pk)
                             .values_list("hazard_id", flat=True)), {"flood", "storm"})
        self.assertTrue(migrated.get_model("map", "AdaptationCostBenefit").objects.filter(id=adaptation.id).exists())

        MigrationExecutor(connection).migrate(before)
        restored = LegacyExpected.objects.get(id=storm.id)
        self.assertEqual((restored.hazard, restored.parameter_set_id, restored.ead_mean),
                         ("storm", parameters["damages_expected"].pk, 20))

        staging = [("map", "0041_add_damage_quantiles")]
        executor = MigrationExecutor(connection)
        executor.migrate(staging)
        expanded = executor.loader.project_state(staging).apps
        for name, result, amount in (
            ("DamagesExpected", expected, 10),
            ("DamagesExpected", storm, 20),
            ("DamagesRp", period, 30),
        ):
            expanded.get_model("map", name).objects.filter(id=result.id).update(
                quantiles_loaded=True, **dict.fromkeys(DAMAGE_QUANTILE_FIELDS, amount)
            )
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        client = APIClient()
        client.force_authenticate(get_user_model().objects.create_superuser(username="migration-reader"))
        for route, result, hazard, measure, value in (
            ("damages-expected", expected, "flood", "damage_q50", 10),
            ("damages-expected", storm, "storm", "damage_q50", 20),
            ("damages-rp", period, "flood", "damage_q50", 30),
        ):
            response = client.get(f"/map/{route}/{result.id}")
            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertEqual((payload["id"], payload["hazard"], payload[measure]), (result.id, hazard, value))
            self.assertEqual(payload["parameters"], {"gwl": 2})
            self.assertNotIn("scenario", payload)

class ExpectedDamageProtectionMigrationTests(TransactionTestCase):
    def test_rejects_defended_only_pairs_and_preserves_undefended_results_on_retry(self):
        before = [("map", "0037_domain_layers_and_hazard_scenarios")]
        after = [("map", "0038_remove_expected_damage_protection_standard")]
        executor = MigrationExecutor(connection)
        self.addCleanup(restore_schema_without_damage_fixtures)
        rewind_empty_damage_schema(executor, before)
        apps = executor.loader.project_state(before).apps
        identity = apps.get_model("map", "LayerIdentity").objects.create(id="roads", kind="feature")
        layer = apps.get_model("map", "FeatureLayer").objects.create(
            identity=identity, sector="transport", subsector="road", asset_type="edge",
        )
        feature, other_feature = [
            apps.get_model("map", "Feature").objects.create(
                layer=layer, string_id=code, properties={}, geom=Point(0, 0, srid=4326),
            )
            for code in ("r1", "r2")
        ]
        hazard = apps.get_model("map", "Hazard").objects.create(code="flood")
        parameters = apps.get_model("map", "ModelParameterSet").objects.create(
            model_type="damages_expected", canonical_key="{}",
        )
        scenario = apps.get_model("map", "HazardScenario").objects.create(hazard=hazard, parameter_set=parameters)
        old_results = apps.get_model("map", "DamagesExpected").objects
        undefended = old_results.create(scenario=scenario, feature=feature, protection_standard=0, ead_mean=42)
        defended = old_results.create(scenario=scenario, feature=feature, protection_standard=100, ead_mean=11)
        unpaired = [
            old_results.create(scenario=scenario, feature=other_feature, protection_standard=standard, ead_mean=7)
            for standard in (50, 100)
        ]

        try:
            with self.assertRaisesMessage(RuntimeError, "Found 1 expected-damage asset/scenario pairs"):
                MigrationExecutor(connection).migrate(after)
            self.assertCountEqual(
                old_results.values_list("id", flat=True), [undefended.id, defended.id, *(row.id for row in unpaired)],
            )
        finally:
            # Repair the pair so the migration can also complete during cleanup.
            other_undefended = old_results.create(
                scenario=scenario, feature=other_feature, protection_standard=0, ead_mean=29,
            )

        executor = MigrationExecutor(connection)
        executor.migrate(after)
        results = executor.loader.project_state(after).apps.get_model("map", "DamagesExpected").objects
        self.assertEqual(dict(results.values_list("id", "ead_mean")), {
            undefended.id: 42, other_undefended.id: 29,
        })
        self.assertEqual(results.get(id=undefended.id).pk, (scenario.pk, feature.pk))

        MigrationExecutor(connection).migrate(before)
        self.assertCountEqual(old_results.values_list("id", "protection_standard"), [
            (undefended.id, 0), (other_undefended.id, 0),
        ])
