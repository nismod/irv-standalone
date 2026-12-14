import json
from urllib.parse import urlencode

from django.contrib.auth.models import Group, User
from django.contrib.gis.geos import Point
from django.test import TestCase
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from map.models import (
    AdaptationCostBenefit, DamagesExpected, Dataset, Feature, FeatureLayer, HazardScenario, LayerIdentity, ModelParameterSet,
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
            ead_mean=amount,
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
                    "field": "ead_mean",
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
        for protector, name in ((123, "Wall"), (456, "Raise")):
            AdaptationCostBenefit.objects.create(
                feature=self.features[0], hazard="flood", protector_feature_id=protector,
                parameter_set=ModelParameterSet.for_values("adaptation", parameters),
                adaptation_name=name, adaptation_protection_level=50,
            )
        response = self.client.get("/map/model-scenarios/adaptation", {"protector_id": 123})
        self.assertEqual(response.json(), [{
            "hazard": "flood", "parameters": parameters,
            "adaptation_name": "Wall", "adaptation_protection_level": 50.0,
        }])
        response = self.client.get("/map/features/123/protected-by", {"parameters": json.dumps(parameters)})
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

    def test_hazard_permissions_apply_to_discovery_map_values_and_sorted_totals(self):
        dataset = Dataset.objects.create(
            id="coastal", label="Coastal", group="hazards",

        )
        parameters = {"gwl": 2}
        self.damage(self.features[0], parameters, hazard="fluvial", amount=10)
        self.damage(self.features[0], parameters, hazard="coastal", amount=90)

        def check(expected_total, hazards):
            response = self.client.get("/map/model-scenarios/damages_expected", {"layer": "roads"})
            self.assertEqual({row["hazard"] for row in response.json()}, hazards)
            query = {
                "layer": "roads", "field": "ead_mean",
                "dimensions": json.dumps({"hazard": "all", "parameters": parameters}),
            }
            response = self.client.post(
                "/map/attributes/damages_expected?" + urlencode(query),
                {"ids": [self.features[0].pk]}, format="json",
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()[str(self.features[0].pk)], expected_total)
            response = self.client.get("/map/features/sorted-by/damages_expected", query)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["items"][0]["value"], expected_total)

        # A result hazard with no raster dataset (fluvial) remains available.
        check(10, {"fluvial"})
        group = Group.objects.create(name="coastal-data")
        dataset.access_groups.add(group)
        self.user.groups.add(group)
        check(100, {"fluvial", "coastal"})
        self.user.groups.remove(group)
        self.user.is_superuser = True
        self.user.save(update_fields=["is_superuser"])
        check(100, {"fluvial", "coastal"})

    def test_adaptation_discovery_and_protected_features_exclude_restricted_hazards(self):
        Dataset.objects.create(
            id="coastal", label="Coastal", group="hazards",

        )
        for hazard in ("coastal", "flood"):
            AdaptationCostBenefit.objects.create(
                feature=self.features[0], hazard=hazard, protector_feature_id=123,
                parameter_set=ModelParameterSet.for_values("adaptation", {"gwl": 2}),
                adaptation_name="Wall", adaptation_protection_level=50, adaptation_cost=20,
            )
        response = self.client.get("/map/model-scenarios/adaptation", {"protector_id": 123})
        self.assertEqual([row["hazard"] for row in response.json()], ["flood"])
        response = self.client.get("/map/features/123/protected-by", {"parameters": json.dumps({"gwl": 2})})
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

    def test_all_hazards_uses_one_exact_parameter_set_per_hazard(self):
        road, power = self.features
        self.damage(road, {"SLR": 20}, hazard="coastal", amount=100)
        self.damage(road, {"GWL": 2}, hazard="fluvial", amount=10)
        self.damage(road, {"GWL": 2}, hazard="pluvial", amount=5)
        self.damage(power, {"GWL": 2}, hazard="fluvial", amount=7)
        # Exclude other scenarios, schemas, and hazards outside the selection.
        self.damage(road, {"SLR": 0}, hazard="coastal", amount=1000)
        self.damage(road, {"GWL": 3}, hazard="fluvial", amount=1000)
        self.damage(road, {"GWL": 2, "SLR": 20}, hazard="fluvial", amount=1000)
        self.damage(road, {"GWL": 2}, hazard="wind", amount=1000)
        dimensions = {
            "hazard": "all", "parameters": {"SLR": 20, "GWL": 2},
            "hazard_parameters": {"coastal": {"SLR": 20}, "fluvial": {"GWL": 2}, "pluvial": {"GWL": 2}},
        }

        def check(expected, selected_dimensions=None):
            query = {"layer": "roads", "field": "ead_mean", "dimensions": json.dumps(selected_dimensions or dimensions)}
            response = self.client.post(
                "/map/attributes/damages_expected?" + urlencode(query),
                {"ids": [road.pk, power.pk, 999999]}, format="json",
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {str(road.pk): expected, str(power.pk): None, "999999": None})
            response = self.client.get("/map/features/sorted-by/damages_expected", query)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["total"], 1)
            self.assertEqual(response.json()["items"][0]["value"], expected)

        check(115)
        check(15, {
            "parameters": {"GWL": 2},
            "hazard_parameters": {"fluvial": {"GWL": 2}, "pluvial": {"GWL": 2}},
        })
        check(110, {
            "parameters": {"SLR": 20, "GWL": 2},
            "hazard_parameters": {"coastal": {"SLR": 20}, "fluvial": {"GWL": 2}},
        })
        Dataset.objects.create(
            id="coastal", label="Coastal", group="hazards",

        )
        check(15)  # Explicit hazard selections must still respect permissions.

    def test_all_hazard_parameter_mapping_must_match_the_combined_controls(self):
        self.damage(self.features[0], {"GWL": 2})
        base = {"hazard": "all", "parameters": {"GWL": 2}}
        for extra in (
            {"hazard": None},
            {"hazard_parameters": {}},
            {"hazard_parameters": {"flood": {"GWL": 3}}},
            {"hazard_parameters": {"flood": {"other": 2}}},
            {"hazard_parameters": {"all": {"GWL": 2}}},
            {"hazard_parameters": {"flood": {"GWL": 2}}, "hazard": "flood"},
        ):
            query = {"layer": "roads", "field": "ead_mean", "dimensions": json.dumps({**base, **extra})}
            with self.subTest(extra=extra):
                response = self.client.post(
                    "/map/attributes/damages_expected?" + urlencode(query),
                    {"ids": [self.features[0].pk]}, format="json",
                )
                self.assertEqual(response.status_code, 400)
                self.assertEqual(self.client.get("/map/features/sorted-by/damages_expected", query).status_code, 400)

        # Omitting hazard is valid only when the contributing hazards are explicit.
        query["dimensions"] = json.dumps({"parameters": {"GWL": 2}})
        response = self.client.post(
            "/map/attributes/damages_expected?" + urlencode(query),
            {"ids": [self.features[0].pk]}, format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.get("/map/features/sorted-by/damages_expected", query).status_code, 400)

    def test_rejects_protection_standard_as_a_result_dimension(self):
        feature = self.features[0]
        parameters = {"GWL": 2}
        self.damage(feature, parameters)
        for standard in (0, 100, None, "0"):
            with self.subTest(standard=standard):
                query = {"layer": "roads", "field": "ead_mean", "dimensions": json.dumps({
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
                query = {"layer": "roads", "field": "ead_mean", "dimensions": json.dumps({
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
