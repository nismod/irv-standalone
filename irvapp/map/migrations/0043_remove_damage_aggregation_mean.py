from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("map", "0042_require_damage_quantiles")]

    operations = [migrations.RemoveField("damagesexpected", "mean_damage_for_aggregation")]
