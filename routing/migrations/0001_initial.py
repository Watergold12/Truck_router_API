from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name="FuelStation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("truckstop_id", models.BigIntegerField(db_index=True, unique=True)),
                ("name", models.CharField(max_length=255)),
                ("address", models.CharField(blank=True, max_length=255)),
                ("city", models.CharField(db_index=True, max_length=120)),
                ("state", models.CharField(db_index=True, max_length=2)),
                ("rack_id", models.BigIntegerField(blank=True, null=True)),
                ("retail_price", models.FloatField(help_text="Raw source price; calculations use this unrounded value.")),
                ("latitude", models.FloatField(blank=True, null=True)),
                ("longitude", models.FloatField(blank=True, null=True)),
                ("geocoded_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["truckstop_id"]},
        ),
        migrations.CreateModel(
            name="GeocodeCache",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("query", models.CharField(max_length=255, unique=True)),
                ("latitude", models.FloatField()),
                ("longitude", models.FloatField()),
                ("display_name", models.CharField(blank=True, max_length=500)),
                ("created_at", models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.AddIndex(model_name="fuelstation", index=models.Index(fields=["state", "city"], name="routing_fs_state_city_idx")),
        migrations.AddIndex(model_name="fuelstation", index=models.Index(fields=["latitude", "longitude"], name="routing_fs_lat_lon_idx")),
    ]
