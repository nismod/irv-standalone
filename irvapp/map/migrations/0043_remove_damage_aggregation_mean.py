from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("map", "0042_require_damage_quantiles")]

    operations = [
        # Recreating the column cannot restore its values.
        migrations.RunPython(migrations.RunPython.noop),
        migrations.RemoveField("damagesexpected", "mean_damage_for_aggregation"),
    ]
