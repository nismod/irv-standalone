import json

from django.contrib.gis.db import models
from django.db.models import BigIntegerField, Func
from django.db.models.lookups import Exact

from map.damage_quantiles import damage_quantiles_constraint
from map.model_parameters import canonical_parameter_key

from .core import Feature, Hazard


class SequenceNextValue(Func):
    function = "nextval"
    template = "%(function)s('%(sequence_name)s'::regclass)"
    allowed_default = True

    def __init__(self, sequence_name):
        self.sequence_name = sequence_name
        super().__init__(output_field=BigIntegerField(), sequence_name=sequence_name)

    def deconstruct(self):
        return (
            f"{self.__class__.__module__}.{self.__class__.__name__}",
            [self.sequence_name],
            {},
        )


class ModelParameterSet(models.Model):
    """Reusable set of named values that define a model scenario."""

    model_type = models.CharField(max_length=32)
    canonical_key = models.TextField()
    parameters = models.JSONField()

    class Meta:
        db_table = "model_parameter_set"
        constraints = [
            models.UniqueConstraint(
                fields=["model_type", "canonical_key"],
                name="unique_model_parameter_set",
            ),
            models.CheckConstraint(
                condition=Exact(
                    Func("parameters", function="jsonb_typeof", output_field=models.CharField()),
                    models.Value("object"),
                ),
                name="model_parameter_set_parameters_object",
            ),
        ]

    @classmethod
    def for_values(cls, model_type, values):
        parameter_set, _ = cls.get_or_create_for_values(model_type, values)
        return parameter_set

    @classmethod
    def get_or_create_for_values(cls, model_type, values):
        if not isinstance(values, dict):
            raise ValueError("Model parameters must be a JSON object.")
        if any(not isinstance(name, str) or len(name) > 64 for name in values):
            raise ValueError("Model parameter names must be strings of at most 64 characters.")
        canonical_key = canonical_parameter_key(values)
        parameter_set, created = cls.objects.get_or_create(
            model_type=model_type,
            canonical_key=canonical_key,
            defaults={"parameters": lambda: json.loads(canonical_key)},
        )
        if not created and canonical_parameter_key(parameter_set.parameters) != canonical_key:
            raise ValueError(f"Inconsistent existing parameter set {parameter_set.pk}.")
        return parameter_set, created


class HazardScenario(models.Model):
    hazard = models.ForeignKey(Hazard, models.PROTECT, related_name="scenarios")
    parameter_set = models.ForeignKey(ModelParameterSet, models.CASCADE, related_name="hazard_scenarios")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["hazard", "parameter_set"], name="unique_hazard_scenario"),
        ]

    @classmethod
    def for_values(cls, hazard_code, model_type, values):
        hazard, _ = Hazard.objects.get_or_create(code=hazard_code)
        parameter_set = ModelParameterSet.for_values(model_type, values)
        scenario, _ = cls.objects.get_or_create(hazard=hazard, parameter_set=parameter_set)
        return scenario


class AdaptationKind(models.Model):
    """Reusable adaptation option and its applicability assumptions."""
    name = models.CharField(max_length=128)
    standard_of_protection = models.FloatField(blank=True, null=True)
    damage_curve_scale_damage_fraction = models.FloatField(blank=True, null=True)
    damage_curve_shift_intensity = models.FloatField(blank=True, null=True)
    return_period_truncate = models.FloatField(blank=True, null=True)
    asset_types = models.ManyToManyField(
        "FeatureLayer", blank=True, related_name="adaptation_kinds", through="AdaptationKindAssetTypes",
    )
    hazards = models.ManyToManyField(
        Hazard, blank=True, related_name="adaptation_kinds", through="AdaptationKindHazardsProtected",
    )

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["name", "standard_of_protection"], name="unique_adaptation_kind_protection",
        )]


class AdaptationKindAssetTypes(models.Model):
    adaptation_kind = models.ForeignKey(AdaptationKind, models.CASCADE)
    asset_type = models.ForeignKey("FeatureLayer", models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["adaptation_kind", "asset_type"], name="adapt_kind_asset_type_unique",
        )]


class AdaptationKindHazardsProtected(models.Model):
    adaptation_kind = models.ForeignKey(AdaptationKind, models.CASCADE)
    hazard = models.ForeignKey(Hazard, models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["adaptation_kind", "hazard"], name="adapt_kind_hazard_unique",
        )]


class AdaptationKindCosts(models.Model):
    adaptation_kind = models.ForeignKey(AdaptationKind, models.CASCADE, related_name="costs")
    cost = models.FloatField()
    cost_units = models.CharField(max_length=32)
    recurrence_years = models.PositiveIntegerField(blank=True, null=True)
    currency_year = models.PositiveSmallIntegerField(blank=True, null=True)


class AdaptationIntervention(models.Model):
    adaptation_kind = models.ForeignKey(AdaptationKind, models.PROTECT, related_name="interventions")
    geometry = models.GeometryField(blank=True, null=True)
    cost_npv = models.FloatField(blank=True, null=True)
    protected_features = models.ManyToManyField(
        Feature, blank=True, related_name="adaptation_interventions", through="AdaptationProtection",
    )


class AdaptationProtection(models.Model):
    intervention = models.ForeignKey(AdaptationIntervention, models.CASCADE, related_name="protections")
    feature = models.ForeignKey(Feature, models.CASCADE, related_name="adaptation_protections")

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["intervention", "feature"], name="adaptation_protection_unique",
        )]


class _AdaptationDamagesBase(models.Model):
    intervention = models.ForeignKey(AdaptationIntervention, models.CASCADE)
    feature = models.ForeignKey(Feature, models.CASCADE)
    scenario = models.ForeignKey(HazardScenario, models.PROTECT)
    damage_q05 = models.FloatField(blank=True, null=True)
    damage_q25 = models.FloatField(blank=True, null=True)
    damage_q50 = models.FloatField(blank=True, null=True)
    damage_q75 = models.FloatField(blank=True, null=True)
    damage_q95 = models.FloatField(blank=True, null=True)

    class Meta:
        abstract = True


class AdaptationDamagesExpected(_AdaptationDamagesBase):
    intervention = models.ForeignKey(AdaptationIntervention, models.CASCADE, related_name="expected_damages")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["intervention", "feature", "scenario"], name="adapt_expected_unique_scenario",
            ),
            damage_quantiles_constraint("adaptation_damages_expected"),
        ]


class AdaptationDamagesRP(_AdaptationDamagesBase):
    intervention = models.ForeignKey(AdaptationIntervention, models.CASCADE, related_name="return_period_damages")
    rp = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["intervention", "feature", "scenario", "rp"], name="adapt_rp_unique_scenario",
            ),
            damage_quantiles_constraint("adaptation_damages_rp"),
        ]


class AdaptationCostBenefit(models.Model):
    intervention = models.ForeignKey(AdaptationIntervention, models.CASCADE, related_name="cost_benefit_results")
    feature = models.ForeignKey(Feature, models.CASCADE, related_name="adaptation_results")
    scenario = models.ForeignKey(HazardScenario, models.PROTECT)
    cost_npv = models.FloatField(blank=True, null=True)
    benefit_npv = models.FloatField(blank=True, null=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["intervention", "feature", "scenario"],
            name="adapt_cb_unique_scenario",
        )]


class DamagesExpected(models.Model):
    pk = models.CompositePrimaryKey("scenario_id", "feature_id")
    id = models.BigIntegerField(
        editable=False,
        null=True,
        unique=True,
        db_default=SequenceNextValue("damages_expected_id_seq"),
    )
    feature = models.ForeignKey(Feature, models.CASCADE)
    scenario = models.ForeignKey(HazardScenario, models.PROTECT, db_index=False)
    damage_q05 = models.FloatField(blank=True, null=True)
    damage_q25 = models.FloatField(blank=True, null=True)
    damage_q50 = models.FloatField(blank=True, null=True)
    damage_q75 = models.FloatField(blank=True, null=True)
    damage_q95 = models.FloatField(blank=True, null=True)
    eael_amin = models.FloatField(blank=True, null=True)
    eael_mean = models.FloatField(blank=True, null=True)
    eael_amax = models.FloatField(blank=True, null=True)

    class Meta:
        db_table = "damages_expected"
        constraints = [damage_quantiles_constraint(db_table)]


class DamagesRp(models.Model):
    pk = models.CompositePrimaryKey("scenario_id", "feature_id", "rp")
    id = models.BigIntegerField(
        editable=False,
        null=True,
        unique=True,
        db_default=SequenceNextValue("damages_rp_id_seq"),
    )
    feature = models.ForeignKey(Feature, models.CASCADE)
    scenario = models.ForeignKey(HazardScenario, models.PROTECT, db_index=False)
    rp = models.IntegerField()
    damage_q05 = models.FloatField(blank=True, null=True)
    damage_q25 = models.FloatField(blank=True, null=True)
    damage_q50 = models.FloatField(blank=True, null=True)
    damage_q75 = models.FloatField(blank=True, null=True)
    damage_q95 = models.FloatField(blank=True, null=True)
    loss_amin = models.FloatField(blank=True, null=True)
    loss_mean = models.FloatField(blank=True, null=True)
    loss_amax = models.FloatField(blank=True, null=True)

    class Meta:
        db_table = "damages_rp"
        constraints = [damage_quantiles_constraint(db_table)]
