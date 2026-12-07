from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('paiements', '0005_paiement_encaisseur')]

    operations = [
        migrations.AlterField(
            model_name='paiement', name='statut',
            field=models.CharField(choices=[('EN_ATTENTE', 'En attente'), ('VALIDE', 'Validé'), ('ECHEC', 'Échec'), ('ANNULE', 'Annulé')], default='VALIDE', max_length=20),
        ),
        migrations.AddField(model_name='paiement', name='fournisseur_reference', field=models.CharField(blank=True, db_index=True, max_length=120)),
        migrations.AddField(model_name='paiement', name='telephone_payeur', field=models.CharField(blank=True, max_length=20)),
        migrations.AddField(model_name='paiement', name='message_fournisseur', field=models.CharField(blank=True, max_length=500)),
    ]
