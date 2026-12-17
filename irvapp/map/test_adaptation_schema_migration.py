from django.contrib.gis.geos import Point
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class AdaptationSchemaMigrationTests(TransactionTestCase):
    def test_schema_replacement_intentionally_discards_existing_adaptation_rows(self):
        before = ("map", "0047_enforce_adaptation_damage_uniqueness")
        after = ("map", "0048_adaptationcostbenefit_adaptationdamagesexpected_and_more")
        executor = MigrationExecutor(connection)
        latest = executor.loader.graph.leaf_nodes()
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(latest))
        executor.migrate([before])
        apps = executor.loader.project_state([before]).apps

        identity = apps.get_model("map", "LayerIdentity").objects.create(
            id="adaptation-roads", kind="feature",
        )
        layer = apps.get_model("map", "FeatureLayer").objects.create(
            identity=identity, sector="transport", subsector="road", asset_type="edge",
        )
        feature = apps.get_model("map", "Feature").objects.create(
            layer=layer, string_id="road-1", properties={}, geom=Point(0, 0, srid=4326),
        )
        hazard = apps.get_model("map", "Hazard").objects.create(code="flood")
        parameter_set = apps.get_model("map", "ModelParameterSet").objects.create(
            model_type="damages_expected", canonical_key="{}", parameters={},
        )
        scenario = apps.get_model("map", "HazardScenario").objects.create(
            hazard=hazard, parameter_set=parameter_set,
        )
        kind = apps.get_model("map", "AdaptationKind").objects.create(name="Imported wall")
        kind.asset_types.add(layer)
        kind.hazards.add(hazard)
        apps.get_model("map", "AdaptationKindCost").objects.create(
            adaptation_kind=kind, amount=100, units="currency/feature",
        )
        intervention = apps.get_model("map", "AdaptationIntervention").objects.create(
            adaptation_kind=kind, protector_feature=feature, cost_npv=100,
        )
        intervention.protected_features.add(feature)
        apps.get_model("map", "AdaptationDamage").objects.create(
            intervention=intervention, feature=feature, scenario=scenario, rp=None,
        )
        apps.get_model("map", "AdaptationCostBenefitResult").objects.create(
            intervention=intervention, feature=feature, scenario=scenario,
            cost_npv=100, benefit_npv=200,
        )

        MigrationExecutor(connection).migrate([after])
        migrated = MigrationExecutor(connection).loader.project_state([after]).apps
        for model_name in (
            "AdaptationKind",
            "AdaptationKindAssetTypes",
            "AdaptationKindHazardsProtected",
            "AdaptationKindCosts",
            "AdaptationIntervention",
            "AdaptationProtection",
            "AdaptationDamagesExpected",
            "AdaptationDamagesRP",
            "AdaptationCostBenefit",
        ):
            with self.subTest(model=model_name):
                self.assertEqual(migrated.get_model("map", model_name).objects.count(), 0)
