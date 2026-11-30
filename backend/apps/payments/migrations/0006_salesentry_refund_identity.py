import django.db.models.deletion
from django.db import migrations, models


def link_legacy_refund_entries(apps, schema_editor):
    SalesEntry = apps.get_model("payments", "SalesEntry")
    Refund = apps.get_model("payments", "Refund")
    entries = SalesEntry.objects.filter(
        kind="refund", refund__isnull=True, payment__isnull=False,
    )
    for entry in entries.iterator():
        refund = Refund.objects.filter(
            payment_id=entry.payment_id, status="succeeded", amount=entry.amount,
        ).order_by("completed_at", "id").first()
        if refund is not None and not SalesEntry.objects.filter(refund=refund).exists():
            SalesEntry.objects.filter(pk=entry.pk).update(refund_id=refund.pk)


class Migration(migrations.Migration):
    dependencies = [
        ("payments", "0005_financialadjustment_refund_webhookevent_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="salesentry",
            name="refund",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name="sales_entries", to="payments.refund",
            ),
        ),
        migrations.RunPython(link_legacy_refund_entries, migrations.RunPython.noop),
        migrations.RemoveConstraint(
            model_name="salesentry",
            name="unique_sales_entry_per_payment_and_kind",
        ),
        migrations.AddConstraint(
            model_name="salesentry",
            constraint=models.UniqueConstraint(
                condition=models.Q(("kind", "payment"), ("payment__isnull", False)),
                fields=("payment",), name="unique_sales_payment_entry",
            ),
        ),
        migrations.AddConstraint(
            model_name="salesentry",
            constraint=models.UniqueConstraint(
                condition=models.Q(("kind", "refund"), ("refund__isnull", False)),
                fields=("refund",), name="unique_sales_refund_entry",
            ),
        ),
    ]
