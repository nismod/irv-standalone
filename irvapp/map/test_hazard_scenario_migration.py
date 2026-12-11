from contextlib import redirect_stdout
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.gis.geos import Point
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from rest_framework.test import APIClient


class HazardScenarioMigrationTests(TransactionTestCase):
    def test_existing_layers_and_results_survive_the_migration(self):
        before = [("map", "0036_rename_infrastructurenode_infrastructuretree")]
        after = [("map", "0037_domain_layers_and_hazard_scenarios")]
        executor = MigrationExecutor(connection)
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(after))
        executor.migrate(before)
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

        client = APIClient()
        client.force_authenticate(get_user_model().objects.create_superuser(username="migration-reader"))
        for route, result, hazard, measure, value in (
            ("damages-expected", expected, "flood", "ead_mean", 10),
            ("damages-expected", storm, "storm", "ead_mean", 20),
            ("damages-rp", period, "flood", "damage_mean", 30),
        ):
            response = client.get(f"/map/{route}/{result.id}")
            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertEqual((payload["id"], payload["hazard"], payload[measure]), (result.id, hazard, value))
            self.assertEqual(payload["parameters"], {"gwl": 2})
            self.assertNotIn("scenario", payload)

        MigrationExecutor(connection).migrate(before)
        restored = LegacyExpected.objects.get(id=storm.id)
        self.assertEqual((restored.hazard, restored.parameter_set_id, restored.ead_mean),
                         ("storm", parameters["damages_expected"].pk, 20))
