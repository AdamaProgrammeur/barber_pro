from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('file_attente', '0002_alter_fileattente_options_fileattente_heure_debut_and_more'),
        ('salon', '0005_usersalon_coiffeur_role'),
    ]

    operations = [
        migrations.AddField(
            model_name='fileattente',
            name='coiffeur',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='prestations_realisees',
                to='salon.usersalon',
            ),
        ),
        migrations.AddField(
            model_name='fileattente',
            name='coiffeur_nom',
            field=models.CharField(blank=True, max_length=200),
        ),
    ]
