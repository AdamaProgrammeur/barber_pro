from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("services", "0002_alter_service_options_remove_service_date_creation_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="service",
            name="duree_estimee",
            field=models.PositiveSmallIntegerField(
                default=30,
                help_text="Durée estimée en minutes",
                validators=[MinValueValidator(1), MaxValueValidator(480)],
            ),
        ),
    ]
