from django.db.models import OuterRef, Subquery
from django.db import connections
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from map.permissions import accessible_feature_layers, inaccessible_hazard_ids
from map.serializers import ModelParametersField

from map.models import (
    AdaptationCostBenefit, DamagesExpected, Feature, HazardScenario, ModelParameterSet,
)


class ModelScenarioSerializer(serializers.Serializer):
    hazard = serializers.CharField()
    parameters = ModelParametersField()
    adaptation_name = serializers.CharField(required=False)
    adaptation_protection_level = serializers.FloatField(required=False)


def scenario_combinations(model, names, scenario_ids):
    """Seek the next distinct index prefix without walking duplicate results.

    The scenario indexes put these columns before feature_id. Each recursive
    step reads one combination then seeks beyond that entire prefix, making
    discovery proportional to the number of scenarios, not feature results.
    All SQL identifiers come from model fields, never request values.
    """
    if not scenario_ids:
        return []
    connection = connections[model.objects.db]
    quote = connection.ops.quote_name
    index_columns = [quote(model._meta.get_field(name).column) for name in names]
    columns = ", ".join(index_columns)
    previous = ", ".join(f"previous.{quote(name)}" for name in names)
    following = ", ".join(f"following.{quote(name)}" for name in names)
    table = quote(model._meta.db_table)
    sql = f"""
        WITH RECURSIVE scenario_keys AS (
            (SELECT {columns} FROM {table} ORDER BY {columns} LIMIT 1)
            UNION ALL
            SELECT {following} FROM scenario_keys AS previous
            CROSS JOIN LATERAL (
                SELECT {columns} FROM {table}
                WHERE ({columns}) > ({previous})
                ORDER BY {columns} LIMIT 1
            ) AS following
        )
        SELECT {columns} FROM scenario_keys WHERE {index_columns[0]} = ANY(%s)
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, [scenario_ids])
        return [dict(zip(names, row)) for row in cursor.fetchall()]


class ModelScenariosView(APIView):
    """Discover complete scenarios that have results in the requested scope."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter("layer", str, many=True),
            *[OpenApiParameter(name, str) for name in (
                "sector", "subsector", "asset_type", "hazard",
            )],
            OpenApiParameter("protector_id", int),
        ],
        responses=ModelScenarioSerializer(many=True),
    )
    def get(self, request, field_group):
        if field_group == "adaptation":
            return self._adaptation_scenarios(request)
        models = {
            "damages_expected": (DamagesExpected, ("scenario_id",)),
        }
        if field_group not in models:
            return Response({"field_group": ["Invalid field group."]}, status=400)
        model, index_fields = models[field_group]
        hazard = request.query_params.get("hazard")
        if hazard == "all" or len(request.query_params.getlist("hazard")) > 1:
            return Response({"hazard": ["Select a single hazard when filtering the catalogue."]}, status=400)
        restricted = inaccessible_hazard_ids(request.user)
        # Resolve the small scenario or parameter-set table first. A join against its
        # model_type statistics can make PostgreSQL severely underestimate the
        # result count after a backfill and choose millions of feature lookups.
        damage_scenarios = {}
        if field_group == "damages_expected":
            scenarios = HazardScenario.objects.filter(parameter_set__model_type=field_group).exclude(
                hazard_id__in={*restricted, "all"},
            )
            if hazard is not None:
                scenarios = scenarios.filter(hazard_id=hazard)
            damage_scenarios = {
                scenario_id: (hazard_code, parameter_set_id)
                for scenario_id, hazard_code, parameter_set_id in scenarios.values_list(
                    "id", "hazard_id", "parameter_set_id",
                )
            }
            scenario_ids = list(damage_scenarios)
        else:
            scenario_ids = list(ModelParameterSet.objects.filter(
                model_type=field_group,
            ).values_list("id", flat=True))

        permitted_layers = accessible_feature_layers(request.user)
        scoped_results = model.objects.filter(feature__layer__in=permitted_layers)
        layers = request.query_params.getlist("layer")
        layer_filters = {}
        if layers:
            scoped_results = scoped_results.filter(feature__layer_id__in=layers)
            layer_filters["pk__in"] = layers
        for name in ("sector", "subsector", "asset_type"):
            value = request.query_params.get(name)
            if value is not None:
                scoped_results = scoped_results.filter(**{f"feature__layer__{name}": value})
                layer_filters[name] = value
        protector_id = request.query_params.get("protector_id")
        if protector_id is not None:
            if field_group != "adaptation":
                return Response({"protector_id": ["Only supported for adaptation."]}, status=400)
            try:
                protector_id = serializers.IntegerField().run_validation(protector_id)
            except serializers.ValidationError as exc:
                return Response({"protector_id": exc.detail}, status=status.HTTP_400_BAD_REQUEST)
            scoped_results = scoped_results.filter(intervention__protections__feature_id=protector_id)

        candidates = scenario_combinations(model, index_fields, scenario_ids)
        if field_group == "adaptation":
            candidates = [row for row in candidates if row["hazard"] not in restricted]
            if hazard is not None:
                candidates = [row for row in candidates if row["hazard"] == hazard]
        if layer_filters:
            features = Feature.objects.filter(layer_id=OuterRef("pk"))
            bounds = list(permitted_layers.filter(**layer_filters).annotate(
                first_id=Subquery(features.order_by("id").values("id")[:1]),
                last_id=Subquery(features.order_by("-id").values("id")[:1]),
            ).values("pk", "first_id", "last_id"))

            def available(row):
                checks = [scoped_results.filter(
                    **row, feature__layer_id=bound["pk"],
                    feature_id__gte=bound["first_id"], feature_id__lte=bound["last_id"],
                ).order_by() for bound in bounds if bound["first_id"] is not None]
                if not checks:
                    return False
                # Ranges only narrow the index search. Exact layer membership
                # is still checked, including when feature IDs are interleaved.
                return checks[0].union(*checks[1:], all=True).exists()
        else:
            def available(row):
                return scoped_results.filter(**row).exists()

        rows = [row for row in candidates if available(row)]
        if field_group == "damages_expected":
            for row in rows:
                row["hazard"], row["parameter_set_id"] = damage_scenarios[row.pop("scenario_id")]
        parameter_sets = ModelParameterSet.objects.filter(
            pk__in={row["parameter_set_id"] for row in rows},
        ).values_list("pk", "parameters")
        # The scenario sort below previously received dicts in parameter name order.
        values = {pk: dict(sorted(parameters.items())) for pk, parameters in parameter_sets}
        payload = [
            {"parameters": values[row.pop("parameter_set_id")], **row}
            for row in rows
        ]
        payload.sort(key=lambda row: (
            row["hazard"],
            row.get("adaptation_name", ""),
            row.get("adaptation_protection_level", 0),
            str(row["parameters"]),
        ))
        return Response(ModelScenarioSerializer(payload, many=True).data)

    def _adaptation_scenarios(self, request):
        hazard = request.query_params.get("hazard")
        if hazard == "all" or len(request.query_params.getlist("hazard")) > 1:
            return Response({"hazard": ["Select a single hazard when filtering the catalogue."]}, status=400)
        restricted = inaccessible_hazard_ids(request.user)
        rows = AdaptationCostBenefit.objects.filter(
            feature__layer__in=accessible_feature_layers(request.user),
            scenario__parameter_set__model_type="damages_expected",
        ).exclude(scenario__hazard_id__in={*restricted, "all"})
        if hazard is not None:
            rows = rows.filter(scenario__hazard_id=hazard)
        for name in ("layer", "sector", "subsector", "asset_type"):
            value = request.query_params.getlist(name) if name == "layer" else request.query_params.get(name)
            if value:
                rows = rows.filter(**{("feature__layer_id__in" if name == "layer" else f"feature__layer__{name}"): value})
        protector_id = request.query_params.get("protector_id")
        if protector_id is not None:
            try:
                protector_id = serializers.IntegerField().run_validation(protector_id)
            except serializers.ValidationError as exc:
                return Response({"protector_id": exc.detail}, status=status.HTTP_400_BAD_REQUEST)
            rows = rows.filter(intervention__protections__feature_id=protector_id)
        combinations = rows.values_list(
            "scenario__hazard_id", "scenario__parameter_set_id",
            "intervention__adaptation_kind__name",
            "intervention__adaptation_kind__standard_of_protection",
        ).distinct()
        parameter_ids = {item[1] for item in combinations}
        parameters = dict(ModelParameterSet.objects.filter(pk__in=parameter_ids).values_list("pk", "parameters"))
        payload = [{
            "hazard": hazard_code,
            "parameters": dict(sorted(parameters[parameter_id].items())),
            "adaptation_name": name,
            "adaptation_protection_level": protection,
        } for hazard_code, parameter_id, name, protection in combinations]
        payload.sort(key=lambda row: (row["hazard"], row["adaptation_name"], row["adaptation_protection_level"], str(row["parameters"])))
        return Response(ModelScenarioSerializer(payload, many=True).data)
