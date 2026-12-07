from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('paiements', '0001_initial'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='paiement',
            options={},
        ),

        migrations.SeparateDatabaseAndState(
            database_operations=[],
            state_operations=[
                migrations.RenameField(
                    model_name='paiement',
                    old_name='date_paiement',
                    new_name='created_at',
                ),
                migrations.RemoveField(
                    model_name='paiement',
                    name='user',
                ),
            ],
        ),

        migrations.AlterField(
            model_name='paiement',
            name='mode_paiement',
            field=models.CharField(
                choices=[
                    ('ESPECE', 'Espèce'),
                    ('ORANGE_MONEY', 'Orange Money'),
                    ('MOOV', 'Moov Africa'),
                ],
                max_length=50,
            ),
        ),

        migrations.AlterField(
            model_name='paiement',
            name='montant',
            field=models.DecimalField(
                decimal_places=2,
                max_digits=10,
            ),
        ),

        migrations.AlterField(
            model_name='paiement',
            name='statut',
            field=models.CharField(
                choices=[
                    ('EN_ATTENTE', 'En attente'),
                    ('EN_COURS', 'En cours'),
                    ('TERMINE', 'Terminé'),
                    ('NON_PAYE', 'Non payé'),
                ],
                max_length=20,
            ),
        ),
    ]
