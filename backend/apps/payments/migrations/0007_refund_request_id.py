from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("payments", "0006_salesentry_refund_identity"),
    ]

    operations = [
        migrations.AddField(
            model_name="refund",
            name="request_id",
            field=models.CharField(blank=True, db_index=True, max_length=64),
        ),
    ]
