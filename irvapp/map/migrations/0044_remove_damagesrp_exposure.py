from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("map", "0043_remove_damage_aggregation_mean")]

    operations = [migrations.RemoveField("damagesrp", "exposure")]
