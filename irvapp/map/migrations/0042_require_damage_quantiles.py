from django.db import migrations, models


def check_coverage(apps, schema_editor):
    problems = []
    for model_name in ("DamagesExpected", "DamagesRp"):
        model = apps.get_model("map", model_name)
        print(f"[map.0042] Checking damage quantile coverage for {model._meta.db_table}", flush=True)
        with schema_editor.connection.cursor() as cursor:
            cursor.execute(f"LOCK TABLE {schema_editor.quote_name(model._meta.db_table)} IN SHARE ROW EXCLUSIVE MODE")
        missing = model.objects.using(schema_editor.connection.alias).filter(quantiles_loaded=False)
        sample = list(missing.order_by("id").values_list("id", flat=True)[:10])
        if sample:
            problems.append(f"{model._meta.db_table}: {missing.count()} rows, sample IDs {sample}")
    if problems:
        raise RuntimeError("Damage quantile backfill is incomplete. " + "; ".join(problems))
    print("[map.0042] Coverage verified. Validating quantiles and updating the damage schema", flush=True)


def quantile_constraint(table):
    fields = tuple(f"damage_q{q}" for q in ("05", "25", "50", "75", "95"))
    missing = models.Q(**{f"{field}__isnull": True for field in fields})
    estimated = models.Q(**{f"{field}__isnull": False for field in fields})
    estimated &= models.Q(damage_q05__gte=0, damage_q95__lt=float("inf"))
    for lower, upper in zip(fields, fields[1:]):
        estimated &= models.Q(**{f"{lower}__lte": models.F(upper)})
    return models.CheckConstraint(condition=missing | estimated, name=f"{table}_valid_quantiles")


class Migration(migrations.Migration):
    dependencies = [("map", "0041_add_damage_quantiles")]

    operations = [
        # Restoring the dropped damage summaries requires the pre-cutover backup.
        migrations.RunPython(check_coverage),
        migrations.AddConstraint("damagesexpected", quantile_constraint("damages_expected")),
        migrations.AddConstraint("damagesrp", quantile_constraint("damages_rp")),
        migrations.RenameField("damagesexpected", "ead_mean", "mean_damage_for_aggregation"),
        migrations.RemoveField("damagesexpected", "ead_amin"),
        migrations.RemoveField("damagesexpected", "ead_amax"),
        migrations.RemoveField("damagesrp", "damage_amin"),
        migrations.RemoveField("damagesrp", "damage_mean"),
        migrations.RemoveField("damagesrp", "damage_amax"),
        migrations.RemoveField("damagesexpected", "quantiles_loaded"),
        migrations.RemoveField("damagesrp", "quantiles_loaded"),
    ]
