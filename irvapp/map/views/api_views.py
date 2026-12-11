import json
from typing import cast

from django.core.exceptions import FieldError
from django.contrib.gis.db.models.functions import AsWKT, Envelope
from django.db.models import ExpressionWrapper, F, FloatField, Q, Sum, Value
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    inline_serializer,
)
from drf_spectacular.types import OpenApiTypes
from rest_framework import status, serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from map.model_parameters import canonical_parameter_key
from map.permissions import accessible_feature_layers, inaccessible_hazard_ids
from map.serializers import (
    SortedFeatureSerializer,
    ProtectedFeatureSerializer,
    AttributeLookupRequestSerializer,
    AttributeLookupResponseSerializer,
)
from map.models import (
    Feature,
    AdaptationCostBenefit,
    DamagesExpected,
    HazardScenario,
)
from .pagination import FastAPIPagination
from .mixins import FieldGroupQueryParsingMixin


def parameter_filter(model_type, parameters):
    return {
        "parameter_set__model_type": model_type,
        "parameter_set__canonical_key": canonical_parameter_key(parameters),
    }


def expected_damage_filter(dimensions, restricted_hazards):
    """Match exactly one selected scenario per hazard before summing results."""
    selections = dimensions.get("hazard_parameters")
    if selections is None:
        selection = Q(**parameter_filter("damages_expected", dimensions["parameters"]))
    else:
        selection = Q(pk__in=[])
        for hazard, parameters in selections.items():
            selection |= Q(hazard_id=hazard, **parameter_filter("damages_expected", parameters))
    scenarios = HazardScenario.objects.filter(selection).exclude(hazard_id__in=restricted_hazards)
    if dimensions.get("hazard") not in (None, "all"):
        scenarios = scenarios.filter(hazard_id=dimensions["hazard"])
    return Q(
        scenario_id__in=list(scenarios.values_list("id", flat=True)),
        protection_standard=dimensions["protection_standard"],
    )


class SortedFeaturesView(FieldGroupQueryParsingMixin, APIView):
    """Return features sorted by a requested attribute value."""

    pagination_class = FastAPIPagination
    serializer_class = SortedFeatureSerializer
    permission_classes = [IsAuthenticated]

    def _layer_filters(self, request):
        filters = {}
        query_fields = {
            "layer": "feature__layer_id",
            "sector": "feature__layer__sector",
            "subsector": "feature__layer__subsector",
            "asset_type": "feature__layer__asset_type",
        }
        for query_param, model_field in query_fields.items():
            value = request.query_params.get(query_param)
            if value is not None:
                filters[model_field] = value
        return filters

    def _serialize_rows(self, rows):
        return [
            {
                "id": row["feature_id"],
                "string_id": row["feature__string_id"],
                "layer": row["feature__layer_id"],
                "bbox_wkt": row["bbox_wkt"],
                "value": row["value"],
            }
            for row in rows
        ]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "field",
                OpenApiTypes.STR,
                OpenApiParameter.QUERY,
                required=True,
                description="Field name to sort by",
            ),
            OpenApiParameter(
                "dimensions",
                OpenApiTypes.STR,
                OpenApiParameter.QUERY,
                required=True,
                description="JSON object with dimension filters",
            ),
            OpenApiParameter(
                "parameters",
                OpenApiTypes.STR,
                OpenApiParameter.QUERY,
                required=False,
                description="JSON object with field parameters",
            ),
            OpenApiParameter(
                "page",
                OpenApiTypes.INT,
                OpenApiParameter.QUERY,
                required=False,
                description="Page number (default 1)",
            ),
            OpenApiParameter(
                "size",
                OpenApiTypes.INT,
                OpenApiParameter.QUERY,
                required=False,
                description="Page size (default 50)",
            ),
            OpenApiParameter(
                "layer",
                OpenApiTypes.STR,
                OpenApiParameter.QUERY,
                required=False,
                description="Filter by layer",
            ),
            OpenApiParameter(
                "sector",
                OpenApiTypes.STR,
                OpenApiParameter.QUERY,
                required=False,
                description="Filter by sector",
            ),
            OpenApiParameter(
                "subsector",
                OpenApiTypes.STR,
                OpenApiParameter.QUERY,
                required=False,
                description="Filter by subsector",
            ),
            OpenApiParameter(
                "asset_type",
                OpenApiTypes.STR,
                OpenApiParameter.QUERY,
                required=False,
                description="Filter by asset type",
            ),
        ],
        responses=inline_serializer(
            'PaginatedSortedFeatureListResponse',
            {
                'items': SortedFeatureSerializer(many=True),
                'total': serializers.IntegerField(),
                'page': serializers.IntegerField(),
                'size': serializers.IntegerField(),
                'pages': serializers.IntegerField(),
            }
        ),
    )
    def get(self, request, field_group):
        field = request.query_params.get("field")
        if not field:
            return Response(
                {"field": ["This query parameter is required."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        dimensions_data, dimensions_parse_error = self._parse_json_query_param(
            request, "dimensions"
        )
        if dimensions_parse_error is not None:
            return Response(
                dimensions_parse_error,
                status=status.HTTP_400_BAD_REQUEST,
            )

        if request.query_params.get("parameters") is None:
            parameters_data = {}
        else:
            parameters_data, parameters_parse_error = (
                self._parse_json_query_param(request, "parameters")
            )
            if parameters_parse_error is not None:
                return Response(
                    parameters_parse_error,
                    status=status.HTTP_400_BAD_REQUEST,
                )

        dimensions, dimensions_error = self._parse_dimensions(
            field_group, dimensions_data
        )
        if dimensions_error is not None:
            return Response(
                dimensions_error,
                status=status.HTTP_400_BAD_REQUEST,
            )
        if dimensions is None:
            return Response(
                {"dimensions": ["Invalid dimensions payload."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        field_params, field_params_error = self._parse_parameters(
            field_group, field, parameters_data
        )
        if field_params_error is not None:
            return Response(
                field_params_error,
                status=status.HTTP_400_BAD_REQUEST,
            )

        base_filters = self._layer_filters(request)
        base_filters["feature__layer__in"] = accessible_feature_layers(request.user)
        restricted_hazards = inaccessible_hazard_ids(request.user)

        try:
            if field_group == "damages_expected":
                query = DamagesExpected.objects.filter(
                    expected_damage_filter(dimensions, restricted_hazards),
                    **base_filters,
                ).annotate(
                    bbox_wkt=AsWKT(Envelope("feature__geom")),
                )
                if dimensions.get("hazard") not in (None, "all"):
                    query = query.annotate(value=F(field))
                else:
                    query = query.values(
                        "feature_id",
                        "feature__string_id",
                        "feature__layer_id",
                        "bbox_wkt",
                    ).annotate(value=Sum(field))
            elif field_group == "adaptation":
                query = AdaptationCostBenefit.objects.filter(
                    **base_filters,
                    hazard=dimensions["hazard"],
                    **parameter_filter(
                        "adaptation", dimensions["parameters"]
                    ),
                    adaptation_name=dimensions["adaptation_name"],
                    adaptation_protection_level=dimensions[
                        "adaptation_protection_level"
                    ],
                ).exclude(hazard__in=restricted_hazards).annotate(
                    bbox_wkt=AsWKT(Envelope("feature__geom")),
                )

                if field == "cost_benefit_ratio":
                    eael_days = 1
                    if field_params is not None:
                        eael_days = field_params["eael_days"]
                    query = query.annotate(
                        value=ExpressionWrapper(
                            (
                                F("avoided_ead_mean")
                                + F("avoided_eael_mean") * Value(eael_days)
                            )
                            / F("adaptation_cost"),
                            output_field=FloatField(),
                        )
                    )
                else:
                    query = query.annotate(value=F(field))
            else:
                return Response(
                    {"field_group": ["Invalid field group."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        except FieldError:
            return Response(
                {"field": ["Invalid field for the requested field group."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if field_group == "damages_expected" and dimensions.get("hazard") not in (None, "all"):
            query = query.values(
                "feature_id",
                "feature__string_id",
                "feature__layer_id",
                "bbox_wkt",
                "value",
            )
        elif field_group == "adaptation":
            query = query.values(
                "feature_id",
                "feature__string_id",
                "feature__layer_id",
                "bbox_wkt",
                "value",
            )

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(
            query.order_by("-value"), request, view=self
        )
        rows = self._serialize_rows(page)
        serializer = self.serializer_class(rows, many=True)
        return paginator.get_paginated_response(serializer.data)


class ProtectedFeaturesView(APIView):
    """Return adaptation options protected by a given feature."""

    serializer_class = ProtectedFeatureSerializer
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "parameters",
                OpenApiTypes.STR,
                OpenApiParameter.QUERY,
                required=True,
                description="JSON object containing model parameters",
            ),
        ],
        responses=ProtectedFeatureSerializer(many=True),
    )
    def get(self, request, protector_id):
        raw_parameters = request.query_params.get("parameters")
        if raw_parameters is None:
            return Response(
                {"parameters": ["This query parameter is required."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            parameters = json.loads(raw_parameters)
        except json.JSONDecodeError:
            return Response(
                {"parameters": ["Must be valid JSON."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = serializers.DictField(child=serializers.JSONField())
        try:
            parameter_validation = serializer.run_validation(parameters)
        except serializers.ValidationError as exc:
            return Response(
                {"parameters": exc.detail},
                status=status.HTTP_400_BAD_REQUEST,
            )

        query = AdaptationCostBenefit.objects.filter(
            protector_feature_id=protector_id,
            feature__layer__in=accessible_feature_layers(request.user),
            hazard__isnull=False,
            **parameter_filter("adaptation", parameter_validation),
        ).exclude(hazard__in=inaccessible_hazard_ids(request.user)).select_related("feature", "feature__layer", "parameter_set").prefetch_related(
            "parameter_set__parameters"
        ).order_by("feature_id", "adaptation_name", "hazard")

        rows = [
            {
                "id": row.feature_id,
                "string_id": row.feature.string_id,
                "layer": row.feature.layer.layer_name,
                "adaptation_name": row.adaptation_name,
                "adaptation_protection_level": row.adaptation_protection_level,
                "adaptation_cost": row.adaptation_cost,
                "avoided_ead_mean": row.avoided_ead_mean,
                "avoided_eael_mean": row.avoided_eael_mean,
                "hazard": row.hazard,
                "parameters": row.parameter_set.values,
            }
            for row in query
        ]
        serializer = self.serializer_class(rows, many=True)
        return Response(serializer.data)


class AttributeLookupView(FieldGroupQueryParsingMixin, APIView):
    """Lookup per-feature values for a field group and variable."""

    serializer_class = AttributeLookupResponseSerializer
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=AttributeLookupRequestSerializer,
        parameters=[
            OpenApiParameter(
                "layer",
                OpenApiTypes.STR,
                OpenApiParameter.QUERY,
                required=True,
                description="Asset layer ID",
            ),
            OpenApiParameter(
                "field",
                OpenApiTypes.STR,
                OpenApiParameter.QUERY,
                required=True,
                description="Field name to look up",
            ),
            OpenApiParameter(
                "dimensions",
                OpenApiTypes.STR,
                OpenApiParameter.QUERY,
                required=True,
                description="JSON object with dimension filters",
            ),
            OpenApiParameter(
                "parameters",
                OpenApiTypes.STR,
                OpenApiParameter.QUERY,
                required=False,
                description="JSON object with field parameters",
            ),
        ],
        responses={
            200: OpenApiResponse(
                response={
                    "type": "object",
                    "additionalProperties": {
                        "type": "number",
                        "format": "double",
                        "nullable": True,
                    },
                }
            )
        },
    )
    def post(self, request, field_group):
        layer = request.query_params.get("layer")
        field = request.query_params.get("field")

        if not layer or not field:
            return Response(
                {
                    "detail": (
                        "Both 'layer' and 'field' query parameters "
                        "are required."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        request_body = request.data
        if isinstance(request_body, list):
            request_body = {"ids": request_body}

        body_serializer = AttributeLookupRequestSerializer(data=request_body)
        if not body_serializer.is_valid():
            return Response(
                body_serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )
        validated_data = cast(
            dict[str, list[int]],
            body_serializer.validated_data,
        )
        ids = validated_data["ids"]

        dimensions_data, dimensions_parse_error = self._parse_json_query_param(
            request, "dimensions"
        )
        if dimensions_parse_error is not None:
            return Response(
                dimensions_parse_error,
                status=status.HTTP_400_BAD_REQUEST,
            )

        if request.query_params.get("parameters") is None:
            parameters_data = {}
        else:
            parameters_data, parameters_parse_error = (
                self._parse_json_query_param(request, "parameters")
            )
            if parameters_parse_error is not None:
                return Response(
                    parameters_parse_error,
                    status=status.HTTP_400_BAD_REQUEST,
                )

        dimensions, dimensions_error = self._parse_dimensions(
            field_group, dimensions_data
        )
        if dimensions_error is not None:
            return Response(
                dimensions_error,
                status=status.HTTP_400_BAD_REQUEST,
            )
        if dimensions is None:
            return Response(
                {"dimensions": ["Invalid dimensions payload."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        field_params, field_params_error = self._parse_parameters(
            field_group, field, parameters_data
        )
        if field_params_error is not None:
            return Response(
                field_params_error,
                status=status.HTTP_400_BAD_REQUEST,
            )

        base_feature_ids = Feature.objects.filter(
            layer_id=layer,
            layer__in=accessible_feature_layers(request.user),
            id__in=ids,
        ).values_list("id", flat=True)

        lookup = {}
        restricted_hazards = inaccessible_hazard_ids(request.user)

        if field_group == "damages_expected":
            query = DamagesExpected.objects.filter(
                expected_damage_filter(dimensions, restricted_hazards),
                feature_id__in=base_feature_ids,
            )

            if dimensions.get("hazard") not in (None, "all"):
                try:
                    lookup = dict(query.values_list("feature_id", field))
                except FieldError:
                    return Response(
                        {"field": ["Invalid field for damages_expected."]},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
            else:
                try:
                    value_rows = query.values("feature_id").annotate(
                        value=Sum(field)
                    )
                except FieldError:
                    return Response(
                        {"field": ["Invalid field for damages_expected."]},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                lookup = {
                    row["feature_id"]: row["value"]
                    for row in value_rows
                }

        elif field_group == "adaptation":
            query = AdaptationCostBenefit.objects.filter(
                feature_id__in=base_feature_ids,
                hazard=dimensions["hazard"],
                **parameter_filter(
                    "adaptation", dimensions["parameters"]
                ),
                adaptation_name=dimensions["adaptation_name"],
                adaptation_protection_level=dimensions[
                    "adaptation_protection_level"
                ],
            ).exclude(hazard__in=restricted_hazards)

            if field == "cost_benefit_ratio":
                eael_days = 1
                if field_params is not None:
                    eael_days = field_params["eael_days"]
                ratio = ExpressionWrapper(
                    (
                        F("avoided_ead_mean")
                        + F("avoided_eael_mean") * Value(eael_days)
                    )
                    / F("adaptation_cost"),
                    output_field=FloatField(),
                )
                value_rows = query.annotate(value=ratio).values_list(
                    "feature_id", "value"
                )
                lookup = dict(value_rows)
            else:
                try:
                    lookup = dict(query.values_list("feature_id", field))
                except FieldError:
                    return Response(
                        {"field": ["Invalid field for adaptation."]},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

        else:
            return Response(
                {"field_group": ["Invalid field group."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        response_data = {
            feature_id: lookup.get(feature_id, None) for feature_id in ids
        }
        serializer = self.serializer_class(response_data)
        return Response(serializer.data)
