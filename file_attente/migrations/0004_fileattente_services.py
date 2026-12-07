from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('file_attente', '0003_fileattente_coiffeur'),
        ('services', '0003_service_duree_estimee'),
    ]

    operations = [
        migrations.AddField(
            model_name='fileattente',
            name='services',
            field=models.ManyToManyField(
                blank=True,
                related_name='tickets_multiprestations',
                to='services.service',
            ),
        ),
    ]
