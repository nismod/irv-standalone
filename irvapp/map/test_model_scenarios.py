import json
from urllib.parse import urlencode

from django.contrib.auth.models import Group, User
from django.contrib.gis.geos import Point
from django.test import TestCase
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from map.damage_quantiles import DAMAGE_QUANTILE_FIELDS
from map.models import (
    AdaptationKind, AdaptationIntervention, AdaptationCostBenefit, AdaptationDamagesExpected,
    DamagesExpected, Dataset, Feature, FeatureLayer, HazardScenario, LayerIdentity, ModelParameterSet,
)


class ModelScenarioTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="scenarios")
        self.client.force_authenticate(self.user)
        access_group = Group.objects.create(name="feature-access")
        self.user.groups.add(access_group)
        dataset = Dataset.objects.create(id="infrastructure", label="Infrastructure", group="infrastructure")
        dataset.access_groups.add(access_group)
        self.features = []
        for name, sector in (("roads", "transport"), ("power", "energy")):
            LayerIdentity.objects.create(id=name, kind="feature", dataset=dataset)
            layer = FeatureLayer.objects.create(
                layer_name=name, sector=sector, subsector=name, asset_type="edge",
            )
            self.features.append(Feature.objects.create(
                layer=layer, string_id=name, properties={}, geom=Point(0, 0, srid=4326),
            ))

    def damage(self, feature, parameters, hazard="flood", amount=10):
        return DamagesExpected.objects.create(
            feature=feature,
            scenario=HazardScenario.for_values(hazard, "damages_expected", parameters),
            **dict.fromkeys(DAMAGE_QUANTILE_FIELDS, amount),
        )

    def test_requires_authentication_and_valid_model(self):
        self.assertEqual(self.client.get("/map/model-scenarios/unknown").status_code, 400)
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get("/map/model-scenarios/damages_expected").status_code, 403)

    def test_returns_only_used_combinations_in_scope_with_json_types(self):
        parameters = {"gwl": 2, "slr": 0.5, "config": {"members": [1, "1"]}}
        self.damage(self.features[0], parameters)
        self.damage(self.features[1], parameters)
        self.damage(self.features[1], {"gwl": 4})
        ModelParameterSet.for_values("damages_expected", {"unused": True})
        response = self.client.get("/map/model-scenarios/damages_expected", {"sector": "transport"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [{
            "hazard": "flood", "parameters": parameters,
        }])
        response = self.client.get("/map/model-scenarios/damages_expected", {"layer": ["roads", "power"]})
        self.assertEqual(len(response.json()), 2)
        self.assertEqual(self.client.get("/map/model-scenarios/damages_expected", {"layer": "missing"}).json(), [])

    def test_preserves_hazard_and_parameter_combinations(self):
        self.damage(self.features[0], {"rcp": "4.5", "epoch": 2050})
        self.damage(self.features[0], {"rcp": "8.5", "epoch": 2050})
        self.damage(self.features[0], {"gwl": 2}, hazard="heat")
        rows = self.client.get("/map/model-scenarios/damages_expected").json()
        self.assertEqual(len(rows), 3)
        rows = self.client.get("/map/model-scenarios/damages_expected", {"hazard": "flood"}).json()
        self.assertEqual({row["parameters"]["rcp"] for row in rows}, {"4.5", "8.5"})
        for hazard in ("all", ["flood", "heat"]):
            with self.subTest(hazard=hazard):
                self.assertEqual(self.client.get("/map/model-scenarios/damages_expected", {"hazard": hazard}).status_code, 400)

    def test_discovery_orders_scenarios_by_parameter_name(self):
        first = {"z": 1, "aa": 0}
        second = {"b": 0}
        self.damage(self.features[0], second)
        self.damage(self.features[0], first)
        rows = self.client.get("/map/model-scenarios/damages_expected", {"hazard": "flood"}).json()
        self.assertEqual([row["parameters"] for row in rows], [first, second])

    def test_exact_lookup_preserves_parameter_value_types(self):
        feature = self.features[0]
        cases = [
            ({"gwl": 2, "epoch": 2050}, {"epoch": 2050, "gwl": 2.0}),
            ({"gwl": "2", "epoch": 2050}, {"gwl": "2", "epoch": 2050}),
            ({"gwl": 2}, {"gwl": 2}),
            ({"gwl": 2, "epoch": None}, {"gwl": 2, "epoch": None}),
            ({"gwl": 2, "epoch": 2050, "slr": 0.5}, {"gwl": 2, "epoch": 2050, "slr": 0.5}),
            ({"coefficient": 1e23}, {"coefficient": 10**23}),
        ]
        for amount, (stored, _) in enumerate(cases, start=1):
            self.damage(feature, stored, amount=amount)
        for amount, (_, selection) in enumerate(cases, start=1):
            with self.subTest(selection=selection):
                query = {
                    "layer": "roads",
                    "field": "damage_q50",
                    "dimensions": json.dumps({"hazard": "flood", "parameters": selection}),
                }
                response = self.client.post(
                    "/map/attributes/damages_expected?" + urlencode(query),
                    {"ids": [feature.pk]}, format="json",
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {str(feature.pk): amount})

    def test_groups_combinations_before_checking_the_feature_scope(self):
        self.damage(self.features[0], {"gwl": 2})
        self.damage(self.features[1], {"gwl": 4})
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(
                "/map/model-scenarios/damages_expected", {"layer": "roads"},
            )
        self.assertEqual([row["parameters"] for row in response.json()], [{"gwl": 2}])
        discovery_queries = [query["sql"] for query in queries if 'WITH RECURSIVE scenario_keys' in query["sql"]]
        self.assertEqual(len(discovery_queries), 1)
        # Discovery must seek between index prefixes, not scan every result
        # with DISTINCT or join every duplicate to a feature geometry row.
        self.assertNotIn('JOIN "features"', discovery_queries[0])
        self.assertNotIn('SELECT DISTINCT', discovery_queries[0])

    def test_adaptation_options_and_protector_scope(self):
        parameters = {"gwl": 2, "slr": 0.5, "epoch": None}
        self.damage(self.features[0], parameters)
        for protector, name in ((123, "Wall"), (456, "Raise")):
            kind = AdaptationKind.objects.create(name=name, standard_of_protection=50)
            protector_feature = self.features[0] if protector == 123 else self.features[1]
            intervention = AdaptationIntervention.objects.create(adaptation_kind=kind)
            intervention.protected_features.add(protector_feature)
            scenario = HazardScenario.for_values("flood", "damages_expected", parameters)
            AdaptationCostBenefit.objects.create(feature=self.features[0], intervention=intervention, scenario=scenario, cost_npv=20)
            AdaptationDamagesExpected.objects.create(intervention=intervention, feature=self.features[0], scenario=scenario, damage_q05=1, damage_q25=2, damage_q50=3, damage_q75=4, damage_q95=5)
        response = self.client.get("/map/model-scenarios/adaptation", {"protector_id": self.features[0].id})
        self.assertEqual(response.json(), [{
            "hazard": "flood", "parameters": parameters,
            "adaptation_name": "Wall", "adaptation_protection_level": 50.0,
        }])
        response = self.client.get(f"/map/features/{self.features[0].id}/protected-by", {"parameters": json.dumps(parameters)})
        self.assertEqual([row["parameters"] for row in response.json()], [parameters])
        self.assertEqual(self.client.get("/map/model-scenarios/adaptation", {"protector_id": "bad"}).status_code, 400)
        self.assertEqual(self.client.get("/map/model-scenarios/damages_expected", {"protector_id": 123}).status_code, 400)

    def test_layer_bounds_do_not_include_interleaved_features_from_other_layers(self):
        Feature.objects.create(
            layer=self.features[0].layer, string_id="last-road", properties={},
            geom=Point(1, 1, srid=4326),
        )
        self.damage(self.features[0], {"gwl": 2})
        self.damage(self.features[1], {"gwl": 4})
        rows = self.client.get(
            "/map/model-scenarios/damages_expected", {"layer": "roads"},
        ).json()
        self.assertEqual([row["parameters"] for row in rows], [{"gwl": 2}])

    def test_hazard_permissions_apply_to_discovery_map_values_and_rankings(self):
        dataset = Dataset.objects.create(id="coastal", label="Coastal", group="hazards")
        parameters = {"gwl": 2}
        feature = self.features[0]
        self.damage(feature, parameters, hazard="fluvial", amount=10)
        self.damage(feature, parameters, hazard="coastal", amount=90)

        def check(expected):
            response = self.client.get("/map/model-scenarios/damages_expected", {"layer": "roads"})
            self.assertEqual({row["hazard"] for row in response.json()}, expected.keys())
            for hazard in ("fluvial", "coastal"):
                query = {
                    "layer": "roads", "field": "damage_q50",
                    "dimensions": json.dumps({"hazard": hazard, "parameters": parameters}),
                }
                response = self.client.post(
                    "/map/attributes/damages_expected", {"ids": [feature.pk]},
                    format="json", query_params=query,
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {str(feature.pk): expected.get(hazard)})
                response = self.client.get("/map/features/sorted-by/damages_expected", query)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    [item["value"] for item in response.json()["items"]],
                    [expected[hazard]] if hazard in expected else [],
                )

        check({"fluvial": 10})
        group = Group.objects.create(name="coastal-data")
        dataset.access_groups.add(group)
        self.user.groups.add(group)
        check({"fluvial": 10, "coastal": 90})
        self.user.groups.remove(group)
        self.user.is_superuser = True
        self.user.save(update_fields=["is_superuser"])
        check({"fluvial": 10, "coastal": 90})

    def test_adaptation_discovery_and_protected_features_exclude_restricted_hazards(self):
        Dataset.objects.create(
            id="coastal", label="Coastal", group="hazards",

        )
        parameters = {"gwl": 2}
        for hazard in ("coastal", "flood"):
            kind, _ = AdaptationKind.objects.get_or_create(name="Wall", defaults={"standard_of_protection": 50})
            intervention = AdaptationIntervention.objects.create(adaptation_kind=kind)
            intervention.protected_features.add(self.features[0])
            scenario = HazardScenario.for_values(hazard, "damages_expected", parameters)
            AdaptationCostBenefit.objects.create(feature=self.features[0], intervention=intervention, scenario=scenario, cost_npv=20)
            AdaptationDamagesExpected.objects.create(intervention=intervention, feature=self.features[0], scenario=scenario, damage_q05=1, damage_q25=2, damage_q50=3, damage_q75=4, damage_q95=5)
            DamagesExpected.objects.create(feature=self.features[0], scenario=scenario, damage_q05=2, damage_q25=3, damage_q50=4, damage_q75=5, damage_q95=6)
        response = self.client.get("/map/model-scenarios/adaptation", {"protector_id": self.features[0].id})
        self.assertEqual([row["hazard"] for row in response.json()], ["flood"])
        response = self.client.get(f"/map/features/{self.features[0].id}/protected-by", {"parameters": json.dumps(parameters)})
        self.assertEqual([row["hazard"] for row in response.json()], ["flood"])
        query = {"layer": "roads", "field": "adaptation_cost", "dimensions": json.dumps({
            "hazard": "coastal", "parameters": {"gwl": 2}, "adaptation_name": "Wall",
            "adaptation_protection_level": 50,
        })}
        response = self.client.get("/map/features/sorted-by/adaptation", query)
        self.assertEqual(response.json()["items"], [])
        response = self.client.post(
            "/map/attributes/adaptation?" + urlencode(query),
            {"ids": [self.features[0].pk]}, format="json",
        )
        self.assertEqual(response.json()[str(self.features[0].pk)], None)

    def test_rejects_protection_standard_as_a_result_dimension(self):
        feature = self.features[0]
        parameters = {"GWL": 2}
        self.damage(feature, parameters)
        for standard in (0, 100, None, "0"):
            with self.subTest(standard=standard):
                query = {"layer": "roads", "field": "damage_q50", "dimensions": json.dumps({
                    "hazard": "flood", "parameters": parameters, "protection_standard": standard,
                })}
                response = self.client.post(
                    "/map/attributes/damages_expected?" + urlencode(query),
                    {"ids": [feature.pk]}, format="json",
                )
                self.assertEqual(response.status_code, 400)
                self.assertIn("protection_standard", response.json())
                sorted_response = self.client.get("/map/features/sorted-by/damages_expected", query)
                self.assertEqual(sorted_response.status_code, 400)
                self.assertIn("protection_standard", sorted_response.json())

    def test_protection_standard_is_an_ordinary_model_parameter(self):
        feature = self.features[0]
        scenarios = [
            ({"rcp": "4.5", "epoch": 2050, "protection_standard": standard}, amount)
            for standard, amount in ((0, 10), (100, 3))
        ]
        for parameters, amount in scenarios:
            self.damage(feature, parameters, amount=amount)

        catalogue = self.client.get("/map/model-scenarios/damages_expected", {"layer": "roads"})
        self.assertEqual(catalogue.status_code, 200)
        self.assertCountEqual(catalogue.json(), [
            {"hazard": "flood", "parameters": parameters} for parameters, _ in scenarios
        ])

        for parameters, amount in scenarios:
            with self.subTest(parameters=parameters):
                query = {"layer": "roads", "field": "damage_q50", "dimensions": json.dumps({
                    "hazard": "flood", "parameters": parameters,
                })}
                response = self.client.post(
                    "/map/attributes/damages_expected?" + urlencode(query),
                    {"ids": [feature.pk]}, format="json",
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()[str(feature.pk)], amount)
                sorted_response = self.client.get("/map/features/sorted-by/damages_expected", query)
                self.assertEqual(sorted_response.status_code, 200)
                self.assertEqual(sorted_response.json()["items"][0]["value"], amount)
