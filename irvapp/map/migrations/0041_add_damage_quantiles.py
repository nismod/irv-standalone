from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("map", "0040_repair_large_parameter_keys")]

    operations = [
        operation
        for model in ("damagesexpected", "damagesrp")
        for operation in [
            *[
                migrations.AddField(model, f"damage_q{percentile}", models.FloatField(blank=True, null=True))
                for percentile in ("05", "25", "50", "75", "95")
            ],
            migrations.AddField(model, "quantiles_loaded", models.BooleanField(db_default=False)),
        ]
    ]
