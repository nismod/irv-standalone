from rest_framework import viewsets
from django.db.models import Prefetch, Q
from rest_framework.permissions import IsAuthenticated
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
)

from map.serializers import (
    FeatureSerializer,
    FeatureDetailSerializer,
    AdaptationCostBenefitSerializer,
    AdaptationResultSerializer,
    DamagesExpectedSerializer,
    DamagesRpSerializer,
    DatasetSerializer,
    NetworkLayerStyleSerializer,
    RasterLayerSerializer,
    FeatureLayerSerializer,
)
from map.models import (
    Feature,
    AdaptationCostBenefit,
    AdaptationCostBenefitResult,
    DamagesExpected,
    DamagesRp,
    Dataset,
    FeatureLayerStyle,
    RasterLayer,
    FeatureLayer,
)
from map.permissions import HasDatasetAccess, accessible_feature_layers, inaccessible_hazard_ids


class FeatureViewset(viewsets.ReadOnlyModelViewSet):
    queryset = Feature.objects.all()
    serializer_class = FeatureSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = super().get_queryset().filter(layer__in=accessible_feature_layers(self.request.user))
        if self.action == "retrieve":
            restricted = inaccessible_hazard_ids(self.request.user)
            return queryset.prefetch_related(
                Prefetch("adaptationcostbenefitresult_set", queryset=AdaptationCostBenefitResult.objects.exclude(
                    scenario__hazard_id__in=restricted,
                ).select_related("intervention__adaptation_kind", "scenario__parameter_set", "scenario")),
                Prefetch("damagesexpected_set", queryset=DamagesExpected.objects.exclude(
                    scenario__hazard_id__in=restricted,
                ).select_related("scenario").prefetch_related("scenario__parameter_set")),
                Prefetch("damagesrp_set", queryset=DamagesRp.objects.exclude(
                    scenario__hazard_id__in=restricted,
                ).select_related("scenario").prefetch_related("scenario__parameter_set")),
            )
        return queryset

    def get_serializer_class(self):  # type: ignore[override]
        if self.action == "retrieve":
            return FeatureDetailSerializer
        return FeatureSerializer


class AdaptationCostBenefitViewset(viewsets.ReadOnlyModelViewSet):
    queryset = AdaptationCostBenefit.objects.all()
    serializer_class = AdaptationCostBenefitSerializer
    permission_classes = [IsAuthenticated]
    lookup_field = "id"

    def get_queryset(self):
        return super().get_queryset().filter(
            feature__layer__in=accessible_feature_layers(self.request.user)
        ).exclude(hazard__in=inaccessible_hazard_ids(self.request.user)).prefetch_related("parameter_set")


class AdaptationResultViewset(viewsets.ReadOnlyModelViewSet):
    queryset = AdaptationCostBenefitResult.objects.all()
    serializer_class = AdaptationResultSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return self.queryset.filter(
            feature__layer__in=accessible_feature_layers(self.request.user)
        ).exclude(
            scenario__hazard_id__in=inaccessible_hazard_ids(self.request.user)
        ).select_related("feature", "intervention__adaptation_kind", "scenario__parameter_set", "scenario")


class DamagesExpectedViewset(viewsets.ReadOnlyModelViewSet):
    queryset = DamagesExpected.objects.all()
    serializer_class = DamagesExpectedSerializer
    permission_classes = [IsAuthenticated]
    lookup_field = "id"

    def get_queryset(self):
        return super().get_queryset().filter(
            feature__layer__in=accessible_feature_layers(self.request.user)
        ).exclude(scenario__hazard_id__in=inaccessible_hazard_ids(self.request.user)).select_related(
            "scenario"
        ).prefetch_related("scenario__parameter_set")


class DamagesRpViewset(viewsets.ReadOnlyModelViewSet):
    queryset = DamagesRp.objects.all()
    serializer_class = DamagesRpSerializer
    permission_classes = [IsAuthenticated]
    lookup_field = "id"

    def get_queryset(self):
        return super().get_queryset().filter(
            feature__layer__in=accessible_feature_layers(self.request.user)
        ).exclude(scenario__hazard_id__in=inaccessible_hazard_ids(self.request.user)).select_related(
            "scenario"
        ).prefetch_related("scenario__parameter_set")


class DatasetViewset(viewsets.ReadOnlyModelViewSet):
    queryset = Dataset.objects.all()
    serializer_class = DatasetSerializer
    permission_classes = [IsAuthenticated, HasDatasetAccess]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="group",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                required=False,
                description=(
                    "Optional dataset group filter "
                    "(for example, hazards)."
                ),
            )
        ]
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(
        responses={
            200: DatasetSerializer,
            403: OpenApiResponse(description="Dataset access denied."),
            404: OpenApiResponse(description="Dataset not found."),
        }
    )
    def retrieve(self, request, *args, **kwargs):
        return super().retrieve(request, *args, **kwargs)

    def get_queryset(self):
        queryset = Dataset.objects.all()
        if self.action == "list":
            queryset = queryset.prefetch_related("access_groups")
        group = self.request.query_params.get("group")
        if group:
            queryset = queryset.filter(group__iexact=group)
        return queryset


class FeatureLayerViewset(viewsets.ReadOnlyModelViewSet):
    queryset = FeatureLayer.objects.all()
    serializer_class = FeatureLayerSerializer
    permission_classes = [IsAuthenticated, HasDatasetAccess]
    lookup_url_kwarg = "layer_name"

    @extend_schema(parameters=[OpenApiParameter("layer_name", str, OpenApiParameter.PATH)])
    def retrieve(self, request, *args, **kwargs):
        return super().retrieve(request, *args, **kwargs)

    def get_queryset(self):
        return FeatureLayer.objects.select_related("identity__dataset").prefetch_related("identity__dataset__access_groups").order_by("pk")


class RasterLayerViewset(viewsets.ReadOnlyModelViewSet):
    queryset = RasterLayer.objects.all()
    serializer_class = RasterLayerSerializer
    permission_classes = [IsAuthenticated, HasDatasetAccess]
    lookup_url_kwarg = "id"

    @extend_schema(parameters=[OpenApiParameter("id", str, OpenApiParameter.PATH)])
    def retrieve(self, request, *args, **kwargs):
        return super().retrieve(request, *args, **kwargs)

    @extend_schema(parameters=[OpenApiParameter(
        "group", str, OpenApiParameter.QUERY, required=False,
        description="Filter by dataset group; hazards also includes unassigned raster layers.",
    )])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        queryset = RasterLayer.objects.select_related("identity__dataset", "tile_source").prefetch_related("identity__dataset__access_groups").order_by("pk")
        group = self.request.query_params.get("group")
        if group and group.lower() == "hazards":
            return queryset.filter(Q(identity__dataset__group__iexact=group) | Q(identity__dataset__isnull=True))
        return queryset.filter(identity__dataset__group__iexact=group) if group else queryset


class NetworkLayerStyleViewset(viewsets.ReadOnlyModelViewSet):
    queryset = FeatureLayerStyle.objects.all()
    serializer_class = NetworkLayerStyleSerializer
    permission_classes = [IsAuthenticated]
