from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("ordenes", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="orden",
            name="estado",
            field=models.CharField(
                choices=[
                    ("pendiente", "Pendiente"),
                    ("pagada", "Pagada"),
                    ("cancelada", "Cancelada"),
                ],
                default="pendiente",
                max_length=10,
            ),
        ),
    ]
