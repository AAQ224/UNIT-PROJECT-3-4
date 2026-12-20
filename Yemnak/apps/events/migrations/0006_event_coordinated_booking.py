from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("events", "0005_event_location_maps_url")]
    operations = [
        migrations.AddField(
            model_name="event", name="coordinated_booking",
            field=models.BooleanField(default=False),
        ),
    ]
