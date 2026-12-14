from django.db import models


DAMAGE_PERCENTILES = ("05", "25", "50", "75", "95")
DAMAGE_QUANTILE_FIELDS = tuple(f"damage_q{percentile}" for percentile in DAMAGE_PERCENTILES)
SYNTHETIC_QUANTILE_FACTORS = (0.7, 0.85, 1, 1.15, 1.3)


def damage_quantiles_constraint(table):
    fields = DAMAGE_QUANTILE_FIELDS
    missing = models.Q(**{f"{field}__isnull": True for field in fields})
    estimated = models.Q(**{f"{field}__isnull": False for field in fields})
    estimated &= models.Q(damage_q05__gte=0, damage_q95__lt=float("inf"))
    for lower, upper in zip(fields, fields[1:]):
        estimated &= models.Q(**{f"{lower}__lte": models.F(upper)})
    return models.CheckConstraint(condition=missing | estimated, name=f"{table}_valid_quantiles")
