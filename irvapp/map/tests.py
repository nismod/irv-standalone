import json

from allauth.account.models import EmailAddress
from django.contrib.auth.models import Group, User
from django.contrib.gis.geos import Point
from django.db import IntegrityError, connection, transaction
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIRequestFactory
from rest_framework.test import APIClient
from raster.models import RasterTileSource

from map.damage_quantiles import DAMAGE_QUANTILE_FIELDS
from map.models import (
    AdaptationKind,
    AdaptationIntervention,
    AdaptationCostBenefit,
    AdaptationDamagesExpected,
    AdaptationDamagesRP,
    DamagesExpected,
    DamagesRp,
    Dataset,
    Feature,
    FeatureLayer,
    HazardScenario,
    ModelParameterSet,
)
from map.model_parameters import canonical_parameter_key
from map.serializers import DatasetSerializer


def make_parameter_set(model_type, **values):
    return ModelParameterSet.for_values(model_type, values)


def grant_layer_access(user, layer):
    dataset = Dataset.objects.create(id=layer.pk, label=layer.pk, group="infrastructure")
    group = Group.objects.create(name=f"access-{layer.pk}")
    dataset.access_groups.add(group)
    user.groups.add(group)
    layer.identity.dataset = dataset
    layer.identity.save(update_fields=["dataset"])


class ModelParameterKeyTests(SimpleTestCase):
    def test_numeric_values_match_after_browser_round_trip(self):
        self.assertEqual(
            canonical_parameter_key({"gwl": 2.0, "slr": 0.5, "epoch": 2050}),
            canonical_parameter_key({"epoch": 2050.0, "slr": 0.5, "gwl": 2}),
        )

    def test_nested_values_are_normalized(self):
        self.assertEqual(
            canonical_parameter_key({"values": [2.0, {"slr": -0.0}]}),
            canonical_parameter_key({"values": [2, {"slr": 0}]}),
        )

    def test_strings_booleans_and_fractional_values_remain_distinct(self):
        keys = {
            canonical_parameter_key({"value": value})
            for value in (2, "2", True, 1, 0.5, None)
        }
        self.assertEqual(len(keys), 6)


class AttributeLookupViewTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="testuser", password="testpass"
        )
        self.client.force_authenticate(user=self.user)
        self.layer = FeatureLayer.objects.create(
            layer_name="roads",
            sector="transport",
            subsector="road",
            asset_type="edge",
        )
        grant_layer_access(self.user, self.layer)
        self.feature_1 = Feature.objects.create(
            string_id="road-1",
            layer=self.layer,
            properties={"name": "A"},
            geom=Point(0.0, 0.0, srid=4326),
        )
        self.feature_2 = Feature.objects.create(
            string_id="road-2",
            layer=self.layer,
            properties={"name": "B"},
            geom=Point(1.0, 1.0, srid=4326),
        )

    def test_parameter_sets_reuse_equivalent_numeric_values(self):
        first = make_parameter_set("damages_expected", gwl=2.0, slr=0.5)
        second = make_parameter_set("damages_expected", slr=0.5, gwl=2)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(second.parameters, {"gwl": 2.0, "slr": 0.5})

    def test_large_parameter_values_survive_the_jsonb_round_trip(self):
        parameters = {"coefficients": [1e23, -1e23]}
        first = make_parameter_set("damages_expected", **parameters)
        second = make_parameter_set("damages_expected", **parameters)
        self.assertEqual(first.pk, second.pk)
        exact_parameters = {"coefficients": [10**23, -(10**23)]}
        self.assertEqual(second.parameters, exact_parameters)
        self.assertEqual(make_parameter_set("damages_expected", **exact_parameters).pk, first.pk)
        nearby = make_parameter_set("damages_expected", coefficients=[int(1e23), -int(1e23)])
        self.assertNotEqual(nearby.pk, first.pk)

    def test_result_ids_are_unique(self):
        cases = [
            (DamagesExpected, {}),
            (DamagesRp, {"rp": 100}),
        ]
        for model, dimensions in cases:
            with self.subTest(model=model.__name__):
                values = {
                    "feature": self.feature_1,
                    **dimensions,
                }
                flood = {"scenario": HazardScenario.for_values("flood", model._meta.db_table, {"gwl": 2})}
                storm = {"scenario": HazardScenario.for_values("storm", model._meta.db_table, {"gwl": 2})}
                result = model.objects.create(**flood, **values)
                self.assertIsNotNone(result.id)
                with self.assertRaises(IntegrityError), transaction.atomic():
                    model.objects.create(id=result.id, **storm, **values)

    def test_damage_lookup_uses_only_the_selected_hazard(self):
        DamagesExpected.objects.create(
            scenario=HazardScenario.for_values("flood", "damages_expected", {"rcp": "8.5", "epoch": 2050}),
            feature=self.feature_1,
            **dict.fromkeys(DAMAGE_QUANTILE_FIELDS, 2.0),
        )
        DamagesExpected.objects.create(
            scenario=HazardScenario.for_values("storm", "damages_expected", {"rcp": "8.5", "epoch": 2050}),
            feature=self.feature_1,
            **dict.fromkeys(DAMAGE_QUANTILE_FIELDS, 1.0),
        )
        DamagesExpected.objects.create(
            scenario=HazardScenario.for_values("flood", "damages_expected", {"rcp": "8.5", "epoch": 2050}),
            feature=self.feature_2,
            **dict.fromkeys(DAMAGE_QUANTILE_FIELDS, 7.0),
        )

        response = self.client.post(
            "/map/attributes/damages_expected",
            data={"ids": [self.feature_1.id, self.feature_2.id, 999999]},
            format="json",
            QUERY_STRING=(
                "layer=roads"
                "&field=damage_q50"
                "&dimensions="
                + json.dumps(
                    {
                        "hazard": "flood",
                        "parameters": {"rcp": "8.5", "epoch": 2050},
                    }
                )
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[str(self.feature_1.id)], 2.0)
        self.assertEqual(response.json()[str(self.feature_2.id)], 7.0)
        self.assertIsNone(response.json()["999999"])

    def test_damage_queries_require_an_explicit_single_hazard(self):
        for dimensions in (
            {"parameters": {}},
            {"hazard": ["flood", "storm"], "parameters": {}},
            {"hazard": "all", "parameters": {}},
            {"parameters": {}, "hazard_parameters": {"flood": {}, "storm": {}}},
            {"hazard": "flood", "parameters": {}, "hazard_parameters": {"storm": {}}},
        ):
            with self.subTest(dimensions=dimensions):
                query = {"layer": "roads", "field": "damage_q95", "dimensions": json.dumps(dimensions)}
                listing = self.client.get("/map/features/sorted-by/damages_expected", query)
                lookup = self.client.post(
                    "/map/attributes/damages_expected",
                    {"ids": [self.feature_1.id]},
                    format="json",
                    query_params=query,
                )
                for response in (listing, lookup):
                    self.assertEqual(response.status_code, 400)
                    self.assertTrue({"hazard", "hazard_parameters"} & response.json().keys())

    def test_damages_expected_lookup_accepts_list_body(self):
        DamagesExpected.objects.create(
            scenario=HazardScenario.for_values("flood", "damages_expected", {"rcp": "8.5", "epoch": 2050}),
            feature=self.feature_1,
            **dict.fromkeys(DAMAGE_QUANTILE_FIELDS, 10.0),
        )

        response = self.client.post(
            "/map/attributes/damages_expected",
            data=[self.feature_1.id],
            format="json",
            QUERY_STRING=(
                "layer=roads"
                "&field=damage_q50"
                "&dimensions="
                + json.dumps(
                    {
                        "hazard": "flood",
                        "parameters": {"rcp": "8.5", "epoch": 2050},
                    }
                )
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[str(self.feature_1.id)], 10.0)

    def test_damages_expected_lookup_accepts_gwl_and_slr_parameters(self):
        DamagesExpected.objects.create(
            feature=self.feature_1,
            scenario=HazardScenario.for_values("flood", "damages_expected", {"gwl": 2.0, "slr": 0.5}),
            **dict.fromkeys(DAMAGE_QUANTILE_FIELDS, 12.0),
        )

        response = self.client.post(
            "/map/attributes/damages_expected",
            data={"ids": [self.feature_1.id]},
            format="json",
            QUERY_STRING=(
                "layer=roads&field=damage_q50&dimensions="
                + json.dumps(
                    {
                        "hazard": "flood",
                        "parameters": {"gwl": 2, "slr": 0.5},
                    }
                )
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[str(self.feature_1.id)], 12.0)

        response = self.client.get(
            "/map/features/sorted-by/damages_expected",
            {
                "layer": "roads",
                "field": "damage_q50",
                "dimensions": json.dumps({
                    "hazard": "flood",
                    "parameters": {"gwl": 2, "slr": 0.5},
                }),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"][0]["value"], 12.0)

    def test_protected_features_match_equivalent_numeric_parameters(self):
        scenario = HazardScenario.for_values("flood", "damages_expected", {"gwl": 2.0})
        kind = AdaptationKind.objects.create(name="wall", standard_of_protection=1.0)
        intervention = AdaptationIntervention.objects.create(adaptation_kind=kind)
        intervention.protected_features.add(self.feature_1)
        AdaptationCostBenefit.objects.create(
            feature=self.feature_1, intervention=intervention, scenario=scenario,
        )
        AdaptationDamagesExpected.objects.create(
            feature=self.feature_1, intervention=intervention, scenario=scenario,
            damage_q05=1, damage_q25=2, damage_q50=3, damage_q75=4, damage_q95=5,
        )
        DamagesExpected.objects.create(
            feature=self.feature_1, scenario=scenario,
            **dict.fromkeys(DAMAGE_QUANTILE_FIELDS, 8.0),
        )
        response = self.client.get(
            f"/map/features/{self.feature_1.id}/protected-by",
            {"parameters": json.dumps({"gwl": 2})},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["id"], self.feature_1.id)

    def test_adaptation_lookup_cost_benefit_ratio(self):
        scenario = HazardScenario.for_values("flood", "damages_expected", {"rcp": "8.5"})
        kind = AdaptationKind.objects.create(name="wall", standard_of_protection=1.0)
        intervention = AdaptationIntervention.objects.create(adaptation_kind=kind)
        AdaptationCostBenefit.objects.create(
            feature=self.feature_1, intervention=intervention, scenario=scenario, cost_npv=20.0,
        )
        AdaptationDamagesExpected.objects.create(
            feature=self.feature_1, intervention=intervention, scenario=scenario,
            damage_q05=5, damage_q25=7, damage_q50=10, damage_q75=12, damage_q95=15,
        )
        DamagesExpected.objects.create(
            feature=self.feature_1, scenario=scenario,
            damage_q05=15, damage_q25=20, damage_q50=35, damage_q75=40, damage_q95=45,
        )

        response = self.client.post(
            "/map/attributes/adaptation",
            data={"ids": [self.feature_1.id]},
            format="json",
            QUERY_STRING=(
                "layer=roads"
                "&field=cost_benefit_ratio"
                "&dimensions="
                + json.dumps(
                    {
                        "hazard": "flood",
                        "parameters": {"rcp": "8.5"},
                        "adaptation_name": "wall",
                        "adaptation_protection_level": 1.0,
                    }
                )
                + "&parameters="
                + json.dumps({"eael_days": 15})
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[str(self.feature_1.id)], 1.25)

    def test_adaptation_expected_and_return_period_damages_use_separate_models(self):
        intervention = AdaptationIntervention.objects.create(
            adaptation_kind=AdaptationKind.objects.create(name="wall"),
        )
        expected_scenario = HazardScenario.for_values(
            "flood", "damages_expected", {"epoch": 2050},
        )
        rp_scenario = HazardScenario.for_values(
            "flood", "damages_rp", {"epoch": 2050},
        )
        expected = AdaptationDamagesExpected.objects.create(
            intervention=intervention, feature=self.feature_1, scenario=expected_scenario,
            **dict(zip(DAMAGE_QUANTILE_FIELDS, (1, 2, 3, 4, 5))),
        )
        return_period = AdaptationDamagesRP.objects.create(
            intervention=intervention, feature=self.feature_1, scenario=rp_scenario, rp=100,
            **dict(zip(DAMAGE_QUANTILE_FIELDS, (2, 3, 4, 5, 6))),
        )
        self.assertEqual(AdaptationDamagesExpected.objects.get(pk=expected.pk).damage_q50, 3)
        self.assertEqual(AdaptationDamagesRP.objects.get(pk=return_period.pk).rp, 100)

    def test_returns_400_for_invalid_field_group(self):
        response = self.client.post(
            "/map/attributes/not-a-group",
            data={"ids": [self.feature_1.id]},
            format="json",
            QUERY_STRING=(
                "layer=roads"
                "&field=ead_mean"
                "&dimensions="
                + json.dumps(
                    {
                        "hazard": "flood",
                        "parameters": {"rcp": "8.5", "epoch": 2050},
                    }
                )
            ),
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("field_group", response.json())

    def test_returns_400_for_invalid_parameters_json(self):
        response = self.client.post(
            "/map/attributes/adaptation",
            data={"ids": [self.feature_1.id]},
            format="json",
            QUERY_STRING=(
                "layer=roads"
                "&field=cost_benefit_ratio"
                "&dimensions="
                + json.dumps(
                    {
                        "hazard": "flood",
                        "parameters": {"rcp": "8.5"},
                        "adaptation_name": "wall",
                        "adaptation_protection_level": 1.0,
                    }
                )
                + "&parameters={not-json"
            ),
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("parameters", response.json())

    def test_returns_400_for_invalid_field_name(self):
        response = self.client.post(
            "/map/attributes/damages_expected",
            data={"ids": [self.feature_1.id]},
            format="json",
            QUERY_STRING=(
                "layer=roads"
                "&field=not_a_real_field"
                "&dimensions="
                + json.dumps(
                    {
                        "hazard": "flood",
                        "parameters": {"rcp": "8.5", "epoch": 2050},
                    }
                )
            ),
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("field", response.json())


class AuthViewTests(TestCase):
    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)
        self.user = User.objects.create_user(
            username="testuser",
            password="testpass",
            email="testuser@example.com",
        )
        EmailAddress.objects.create(
            user=self.user,
            email=self.user.email,
            primary=True,
            verified=True,
        )

    def test_current_user_returns_anonymous_and_sets_csrf_cookie(self):
        response = self.client.get("/auth/me")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"authenticated": False, "user": None},
        )
        self.assertIn("csrftoken", response.cookies)

    def test_login_then_current_user_returns_authenticated_user(self):
        self.client.get("/auth/me")
        csrf_token = self.client.cookies["csrftoken"].value

        login_response = self.client.post(
            "/auth/login",
            data={"username": "testuser", "password": "testpass"},
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        self.assertEqual(login_response.status_code, 200)
        self.assertEqual(login_response.json()["authenticated"], True)
        self.assertEqual(
            login_response.json()["user"]["username"],
            "testuser",
        )

        current_user_response = self.client.get("/auth/me")
        self.assertEqual(current_user_response.status_code, 200)
        self.assertEqual(current_user_response.json()["authenticated"], True)
        self.assertEqual(
            current_user_response.json()["user"]["username"],
            "testuser",
        )

    def test_login_rejects_invalid_credentials(self):
        self.client.get("/auth/me")
        csrf_token = self.client.cookies["csrftoken"].value

        response = self.client.post(
            "/auth/login",
            data={"username": "testuser", "password": "wrong-password"},
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            response.json()["detail"],
            "Invalid username or password.",
        )

    def test_logout_clears_authenticated_session(self):
        self.client.get("/auth/me")
        csrf_token = self.client.cookies["csrftoken"].value

        self.client.post(
            "/auth/login",
            data={"username": "testuser", "password": "testpass"},
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        # Django rotates the CSRF token on login; use the fresh token.
        csrf_token = self.client.cookies["csrftoken"].value

        logout_response = self.client.post(
            "/auth/logout",
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        self.assertEqual(logout_response.status_code, 200)
        self.assertEqual(
            logout_response.json(),
            {"authenticated": False, "user": None},
        )

        current_user_response = self.client.get("/auth/me")
        self.assertEqual(current_user_response.status_code, 200)
        self.assertEqual(
            current_user_response.json(),
            {"authenticated": False, "user": None},
        )


class FeatureRouteTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="testuser", password="testpass"
        )
        self.client.force_authenticate(user=self.user)
        self.layer = FeatureLayer.objects.create(
            layer_name="roads",
            sector="transport",
            subsector="road",
            asset_type="edge",
        )
        grant_layer_access(self.user, self.layer)
        self.feature_1 = Feature.objects.create(
            string_id="road-1",
            layer=self.layer,
            properties={"name": "A"},
            geom=Point(0.0, 0.0, srid=4326),
        )
        self.feature_2 = Feature.objects.create(
            string_id="road-2",
            layer=self.layer,
            properties={"name": "B"},
            geom=Point(1.0, 1.0, srid=4326),
        )

    def test_sorted_features_returns_fastapi_style_page(self):
        DamagesExpected.objects.create(
            scenario=HazardScenario.for_values("flood", "damages_expected", {"rcp": "8.5", "epoch": 2050}),
            feature=self.feature_1,
            **dict.fromkeys(DAMAGE_QUANTILE_FIELDS, 10.0),
        )
        DamagesExpected.objects.create(
            scenario=HazardScenario.for_values("storm", "damages_expected", {"rcp": "8.5", "epoch": 2050}),
            feature=self.feature_1,
            **dict.fromkeys(DAMAGE_QUANTILE_FIELDS, 50.0),
        )
        DamagesExpected.objects.create(
            scenario=HazardScenario.for_values("flood", "damages_expected", {"rcp": "8.5", "epoch": 2050}),
            feature=self.feature_2,
            **dict.fromkeys(DAMAGE_QUANTILE_FIELDS, 7.0),
        )

        response = self.client.get(
            "/map/features/sorted-by/damages_expected",
            {
                "layer": "roads",
                "field": "damage_q50",
                "page": 1,
                "size": 1,
                "dimensions": json.dumps(
                    {
                        "hazard": "flood",
                        "parameters": {"rcp": "8.5", "epoch": 2050},
                    }
                ),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total"], 2)
        self.assertEqual(response.json()["page"], 1)
        self.assertEqual(response.json()["size"], 1)
        self.assertEqual(response.json()["pages"], 2)
        self.assertEqual(response.json()["items"][0]["id"], self.feature_1.id)
        self.assertEqual(response.json()["items"][0]["value"], 10.0)

    def test_protected_features_returns_adaptation_options(self):
        scenario = HazardScenario.for_values("flood", "damages_expected", {"rcp": "8.5"})
        kind = AdaptationKind.objects.create(name="wall", standard_of_protection=1.0)
        intervention = AdaptationIntervention.objects.create(adaptation_kind=kind)
        intervention.protected_features.add(self.feature_1)
        AdaptationCostBenefit.objects.create(
            feature=self.feature_1, intervention=intervention, scenario=scenario, cost_npv=20.0,
        )
        AdaptationDamagesExpected.objects.create(
            feature=self.feature_1, intervention=intervention, scenario=scenario,
            damage_q05=1, damage_q25=2, damage_q50=3, damage_q75=4, damage_q95=5,
        )
        DamagesExpected.objects.create(
            feature=self.feature_1, scenario=scenario,
            **dict.fromkeys(DAMAGE_QUANTILE_FIELDS, 13.0),
        )

        response = self.client.get(
            f"/map/features/{self.feature_1.id}/protected-by",
            {"parameters": json.dumps({"rcp": "8.5"})},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)
        self.assertEqual(response.json()[0]["id"], self.feature_1.id)
        self.assertEqual(response.json()[0]["string_id"], "road-1")
        self.assertEqual(response.json()[0]["adaptation_name"], "wall")
        self.assertEqual(response.json()[0]["parameters"]["rcp"], "8.5")

    def test_feature_detail_route_returns_related_records(self):
        scenario = HazardScenario.for_values("flood", "damages_expected", {"rcp": "8.5", "epoch": 2050})
        kind = AdaptationKind.objects.create(name="wall", standard_of_protection=1.0)
        intervention = AdaptationIntervention.objects.create(adaptation_kind=kind)
        AdaptationCostBenefit.objects.create(
            feature=self.feature_1, intervention=intervention, scenario=scenario, cost_npv=20.0,
        )
        AdaptationDamagesExpected.objects.create(
            feature=self.feature_1, intervention=intervention, scenario=scenario,
            damage_q05=1, damage_q25=2, damage_q50=3, damage_q75=4, damage_q95=5,
        )
        DamagesExpected.objects.create(
            scenario=HazardScenario.for_values("flood", "damages_expected", {"rcp": "8.5", "epoch": 2050}),
            feature=self.feature_1,
            **dict.fromkeys(DAMAGE_QUANTILE_FIELDS, 10.0),
        )
        DamagesRp.objects.create(
            scenario=HazardScenario.for_values("flood", "damages_rp", {"rcp": "8.5", "epoch": 2050}),
            feature=self.feature_1,
            rp=100,
            **dict.fromkeys(DAMAGE_QUANTILE_FIELDS, 2.5),
        )

        response = self.client.get(f"/map/features/{self.feature_1.id}")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["id"], self.feature_1.id)
        self.assertEqual(payload["string_id"], "road-1")
        self.assertEqual(len(payload["adaptation"]), 1)
        self.assertEqual(payload["adaptation"][0]["adaptation_name"], "wall")
        self.assertEqual(len(payload["damages_expected"]), 1)
        self.assertEqual(payload["damages_expected"][0]["parameters"]["epoch"], 2050)
        self.assertEqual(len(payload["damages_return_period"]), 1)
        self.assertEqual(payload["damages_return_period"][0]["rp"], 100)
        self.assertNotIn("damages_npv", payload)


class DatasetRouteTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="testuser", password="testpass"
        )
        self.access_group = Group.objects.create(name="dataset-access")
        self.user.groups.add(self.access_group)
        self.client.force_authenticate(user=self.user)
        self.tile_source = RasterTileSource.objects.create(
            keys=["type", "epoch"],
        )
        datasets = [
            Dataset.objects.create(
                id="flood_extent",
                label="Flood extent",
                group="hazards",
            ),
            Dataset.objects.create(
                id="storm_track",
                label="Storm track",
                group="hazards",
                license="CC-BY",
            ),
            Dataset.objects.create(
                id="roads",
                label="Road network",
                group="networks",
            ),
        ]
        for dataset in datasets:
            dataset.access_groups.add(self.access_group)

    def test_datasets_route_returns_all_datasets_without_group_filter(self):
        response = self.client.get("/map/datasets")

        self.assertEqual(response.status_code, 200)
        payload = response.json()["results"]
        self.assertEqual(len(payload), 3)

    def test_datasets_route_returns_license(self):
        response = self.client.get("/map/datasets/storm_track")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["license"], "CC-BY")
        self.assertNotIn("quantity", response.json())
        self.assertNotIn("unit", response.json())

    def test_datasets_route_filters_by_group(self):
        response = self.client.get("/map/datasets", {"group": "hazards"})

        self.assertEqual(response.status_code, 200)
        payload = response.json()["results"]
        self.assertEqual(len(payload), 2)
        self.assertEqual(
            sorted(item["id"] for item in payload),
            ["flood_extent", "storm_track"],
        )

    def test_datasets_route_filters_by_group_case_insensitive(self):
        response = self.client.get("/map/datasets", {"group": "HAZARDS"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["results"]), 2)

    def test_datasets_route_marks_restricted_datasets(self):
        access_group = Group.objects.create(name="hazard-data")
        restricted = Dataset.objects.get(pk="storm_track")
        restricted.access_groups.clear()
        restricted.access_groups.add(access_group)

        response = self.client.get("/map/datasets")

        self.assertEqual(response.status_code, 200)
        payload = {
            item["id"]: item for item in response.json()["results"]
        }
        self.assertEqual(
            set(payload), {"flood_extent", "storm_track", "roads"})
        self.assertTrue(payload["flood_extent"]["has_access"])
        self.assertFalse(payload["storm_track"]["has_access"])
        self.assertNotIn("access_groups", payload["storm_track"])

    def test_group_member_can_list_and_retrieve_restricted_dataset(self):
        access_group = Group.objects.create(name="hazard-data")
        restricted = Dataset.objects.get(pk="storm_track")
        restricted.access_groups.clear()
        restricted.access_groups.add(access_group)
        self.user.groups.add(access_group)

        list_response = self.client.get("/map/datasets")
        detail_response = self.client.get("/map/datasets/storm_track")

        self.assertEqual(len(list_response.json()["results"]), 3)
        storm_track = next(
            item
            for item in list_response.json()["results"]
            if item["id"] == "storm_track"
        )
        self.assertTrue(storm_track["has_access"])
        self.assertEqual(detail_response.status_code, 200)

    def test_restricted_dataset_detail_returns_forbidden(self):
        access_group = Group.objects.create(name="hazard-data")
        restricted = Dataset.objects.get(pk="storm_track")
        restricted.access_groups.clear()
        restricted.access_groups.add(access_group)

        response = self.client.get("/map/datasets/storm_track")

        self.assertEqual(response.status_code, 403)

    def test_dataset_without_access_groups_is_denied(self):
        dataset = Dataset.objects.get(pk="roads")
        dataset.access_groups.clear()

        list_response = self.client.get("/map/datasets")
        detail_response = self.client.get("/map/datasets/roads")

        roads = next(
            item
            for item in list_response.json()["results"]
            if item["id"] == "roads"
        )
        self.assertFalse(roads["has_access"])
        self.assertEqual(detail_response.status_code, 403)

    def test_dataset_serializer_supports_dict_rows(self):
        dataset = Dataset.objects.get(pk="storm_track")
        request = APIRequestFactory().get("/map/datasets")
        request.user = self.user

        serializer = DatasetSerializer(
            dataset.__class__.objects.values().get(pk=dataset.pk),
            context={"request": request},
        )

        self.assertTrue(serializer.data["has_access"])
