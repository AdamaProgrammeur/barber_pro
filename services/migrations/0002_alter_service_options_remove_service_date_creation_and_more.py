from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('salon', '0001_initial'),
        ('services', '0001_initial'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='service',
            options={},
        ),
        migrations.SeparateDatabaseAndState(
            database_operations=[],
            state_operations=[
                migrations.RemoveField(
                    model_name='service',
                    name='date_creation',
                ),
                migrations.RemoveField(
                    model_name='service',
                    name='description',
                ),
            ],
        ),
        migrations.AlterField(
            model_name='service',
            name='image',
            field=models.ImageField(
                blank=True,
                null=True,
                upload_to='services_img/',
            ),
        ),
        migrations.AlterField(
            model_name='service',
            name='nom',
            field=models.CharField(max_length=100),
        ),
        migrations.AlterField(
            model_name='service',
            name='prix',
            field=models.DecimalField(
                decimal_places=2,
                max_digits=10,
            ),
        ),
        migrations.AlterField(
            model_name='service',
            name='salon',
            field=models.ForeignKey(
                default=None,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='services',
                to='salon.salon',
            ),
        ),
    ]