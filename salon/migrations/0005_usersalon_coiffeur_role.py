from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('salon', '0004_usersalon_actif_usersalon_date_ajout_and_more'),
    ]

    operations = [
        migrations.AlterField(
            model_name='usersalon',
            name='role',
            field=models.CharField(
                choices=[
                    ('admin', 'Admin'),
                    ('gerant', 'Gérant'),
                    ('receptionniste', 'Réceptionniste'),
                    ('employe', 'Employé / Barbier'),
                    ('coiffeur', 'Coiffeur'),
                ],
                default='employe',
                max_length=20,
            ),
        ),
    ]
