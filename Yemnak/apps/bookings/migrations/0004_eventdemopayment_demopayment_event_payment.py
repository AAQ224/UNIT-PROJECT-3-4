import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("bookings", "0003_demopayment"),
        ("events", "0006_event_coordinated_booking"),
    ]
    operations = [
        migrations.CreateModel(
            name="EventDemoPayment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_title", models.CharField(max_length=150)),
                ("event_date", models.DateField()),
                ("amount", models.DecimalField(decimal_places=2, max_digits=20)),
                ("reference", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("event", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="demo_payments", to="events.event")),
            ],
            options={"constraints": [models.CheckConstraint(condition=models.Q(("amount__gte", 0)), name="event_demo_payment_amount_gte_0")]},
        ),
        migrations.AddField(
            model_name="demopayment", name="event_payment",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="lines", to="bookings.eventdemopayment"),
        ),
    ]
