from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .permissions import inaccessible_raster_databases, raster_source_accessible, user_has_dataset_access
from .models import (
    AdaptationCostBenefit,
    AdaptationCostBenefitResult,
    DamagesExpected,
    DamagesRp,
    Dataset,
    Feature,
    FeatureLayerStyle,
    RasterLayer,
    FeatureLayer,
)


class ModelParametersField(serializers.DictField):
    child = serializers.JSONField(allow_null=True)


class AdaptationCostBenefitSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(read_only=True)
    parameters = serializers.SerializerMethodField()

    @extend_schema_field(ModelParametersField())
    def get_parameters(self, instance):
        return instance.parameter_set.parameters

    class Meta:
        model = AdaptationCostBenefit
        exclude = ["parameter_set", "pk"]


class AdaptationResultSerializer(serializers.ModelSerializer):
    adaptation_name = serializers.CharField(source="intervention.adaptation_kind.name", read_only=True)
    adaptation_protection_level = serializers.FloatField(
        source="intervention.adaptation_kind.standard_of_protection", read_only=True
    )
    hazard = serializers.CharField(source="scenario.hazard_id", read_only=True)
    parameters = serializers.JSONField(source="scenario.parameter_set.parameters", read_only=True)

    class Meta:
        model = AdaptationCostBenefitResult
        fields = ["id", "feature", "intervention", "scenario", "hazard", "parameters",
                  "adaptation_name", "adaptation_protection_level", "cost_npv", "benefit_npv"]


class DamageResultSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(read_only=True)
    hazard = serializers.CharField(source="scenario.hazard_id", read_only=True)
    parameters = serializers.SerializerMethodField()

    @extend_schema_field(ModelParametersField())
    def get_parameters(self, instance):
        return instance.scenario.parameter_set.parameters


class DamagesExpectedSerializer(DamageResultSerializer):
    class Meta:
        model = DamagesExpected
        exclude = ["scenario", "pk"]


class DamagesRpSerializer(DamageResultSerializer):
    class Meta:
        model = DamagesRp
        exclude = ["scenario", "pk"]


class DatasetSerializer(serializers.ModelSerializer):
    has_access = serializers.SerializerMethodField()

    @extend_schema_field(serializers.BooleanField())
    def get_has_access(self, dataset):
        user = self.context["request"].user
        if not hasattr(self, "_user_group_ids"):
            self._user_group_ids = set(
                user.groups.values_list("pk", flat=True)
            )
        return user_has_dataset_access(
            user,
            dataset,
            user_group_ids=self._user_group_ids,
        )

    class Meta:
        model = Dataset
        fields = [
            "id",
            "label",
            "group",
            "license",
            "has_access",
        ]


class FeatureLayerSerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="pk", read_only=True)
    layer_name = serializers.CharField(source="pk", read_only=True)
    dataset = serializers.PrimaryKeyRelatedField(source="identity.dataset", read_only=True, allow_null=True)
    has_access = serializers.SerializerMethodField()

    @extend_schema_field(serializers.BooleanField())
    def get_has_access(self, layer):
        if layer.identity.dataset_id is None:
            return False
        if not hasattr(self, "_user_group_ids"):
            self._user_group_ids = set(self.context["request"].user.groups.values_list("pk", flat=True))
        return user_has_dataset_access(self.context["request"].user, layer.identity.dataset, self._user_group_ids)

    class Meta:
        model = FeatureLayer
        fields = ["id", "layer_name", "dataset", "sector", "subsector", "asset_type",
                  "stacking_order", "display_order", "has_access"]


class RasterLayerSerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="pk", read_only=True)
    has_access = serializers.SerializerMethodField()
    dataset = serializers.PrimaryKeyRelatedField(source="identity.dataset", read_only=True, allow_null=True)
    group = serializers.CharField(source="identity.dataset.group", read_only=True, allow_null=True)
    color_range = serializers.ListField(child=serializers.FloatField(), allow_null=True, required=False)

    @extend_schema_field(serializers.BooleanField())
    def get_has_access(self, layer):
        if not hasattr(self, "_user_group_ids"):
            self._user_group_ids = set(self.context["request"].user.groups.values_list("pk", flat=True))
        user = self.context["request"].user
        if not user_has_dataset_access(user, layer.identity.dataset, self._user_group_ids):
            return False
        if not hasattr(self, "_inaccessible_databases"):
            self._inaccessible_databases = inaccessible_raster_databases(user)
        return raster_source_accessible(user, layer.tile_source, self._inaccessible_databases)

    class Meta:
        model = RasterLayer
        fields = ["id", "dataset", "label", "group", "quantity", "unit", "license",
                  "color_scheme", "color_range", "tile_source", "stacking_order", "display_order", "has_access"]


class FeatureSerializer(serializers.ModelSerializer):
    class Meta:
        model = Feature
        fields = ['id', 'string_id', 'layer', 'sublayer', 'properties']


class NetworkLayerStyleSerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="layer_id")
    type = serializers.CharField(source="style_type")
    minZoom = serializers.IntegerField(
        source="min_zoom",
        allow_null=True,
        required=False,
    )

    class Meta:
        model = FeatureLayerStyle
        fields = ["id", "type", "label", "color", "minZoom"]


class FeatureDetailSerializer(serializers.ModelSerializer):
    # Explicitly map to Django's default reverse FK managers.
    adaptation = AdaptationResultSerializer(
        source='adaptationcostbenefitresult_set',
        many=True,
        read_only=True,
    )
    damages_expected = DamagesExpectedSerializer(
        source='damagesexpected_set',
        many=True,
        read_only=True,
    )
    damages_return_period = DamagesRpSerializer(
        source='damagesrp_set',
        many=True,
        read_only=True,
    )
    class Meta:
        model = Feature
        fields = '__all__'


class AttributeLookupRequestSerializer(serializers.Serializer):
    ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
    )


class ExpectedDamagesDimensionsSerializer(serializers.Serializer):
    hazard = serializers.CharField()
    parameters = ModelParametersField()

    def validate_hazard(self, value):
        if value == "all":
            raise serializers.ValidationError("Select a single hazard.")
        return value

    def validate(self, attrs):
        if "protection_standard" in self.initial_data:
            raise serializers.ValidationError({
                "protection_standard": "Specify protection_standard inside parameters, not as a result dimension.",
            })
        if "hazard_parameters" in self.initial_data:
            raise serializers.ValidationError({"hazard_parameters": "Send parameters for the selected hazard."})
        return attrs


class AdaptationDimensionsSerializer(serializers.Serializer):
    hazard = serializers.CharField()
    parameters = ModelParametersField()
    adaptation_name = serializers.CharField()
    adaptation_protection_level = serializers.FloatField()


class AdaptationCostBenefitRatioParametersSerializer(serializers.Serializer):
    eael_days = serializers.IntegerField(min_value=1, max_value=30)

    def validate_eael_days(self, value):
        # Keep parity with FastAPI behavior while upstream data is corrected.
        return value / 15


class ProtectedFeatureSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    string_id = serializers.CharField()
    layer = serializers.CharField()
    adaptation_name = serializers.CharField()
    adaptation_protection_level = serializers.FloatField()
    adaptation_cost = serializers.FloatField(allow_null=True)
    avoided_ead_mean = serializers.FloatField(allow_null=True)
    avoided_eael_mean = serializers.FloatField(allow_null=True)
    hazard = serializers.CharField()
    parameters = ModelParametersField()


class SortedFeatureSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    string_id = serializers.CharField()
    layer = serializers.CharField()
    bbox_wkt = serializers.CharField()
    value = serializers.FloatField(allow_null=True)


class AttributeLookupResponseSerializer(serializers.BaseSerializer):
    """Top-level mapping of feature id to value (or null)."""

    def to_representation(self, instance):
        value_field = serializers.FloatField(allow_null=True, required=False)
        return {
            str(feature_id): (
                value_field.to_representation(value)
                if value is not None
                else None
            )
            for feature_id, value in instance.items()
        }
