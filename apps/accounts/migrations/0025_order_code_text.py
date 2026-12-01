from django.db import migrations, models


def copy_code_values(apps, schema_editor):
    """Copy delivered credentials from the old FK to the new text column."""
    Order = apps.get_model("accounts", "Order")
    rows = Order.objects.exclude(code_id__isnull=True).values_list("id", "code__code")
    for order_id, value in rows:
        Order.objects.filter(pk=order_id).update(code_text=value or "")


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0024_add_owed_quantity_and_package_requires_info"),
    ]

    operations = [
        migrations.AddField(
            model_name="order",
            name="code_text",
            field=models.CharField(
                blank=True,
                help_text="The credentials delivered for an on-demand order.",
                max_length=500,
            ),
        ),
        migrations.RunPython(copy_code_values, migrations.RunPython.noop),
        migrations.RemoveField(model_name="order", name="code"),
        migrations.RenameField(model_name="order", old_name="code_text", new_name="code"),
    ]
