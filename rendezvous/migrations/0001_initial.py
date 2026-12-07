from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ('clients', '0003_optional_contact'),
        ('salon', '0004_usersalon_actif_usersalon_date_ajout_and_more'),
        ('services', '0003_service_duree_estimee'),
    ]

    operations = [
        migrations.CreateModel(
            name='Rendezvous',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('date_heure', models.DateTimeField()),
                ('statut', models.CharField(choices=[('EN_ATTENTE', 'En attente'), ('CONFIRME', 'Confirmé'), ('TERMINE', 'Terminé'), ('ANNULE', 'Annulé')], default='EN_ATTENTE', max_length=12)),
                ('notes', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('client', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='rendezvous', to='clients.client')),
                ('salon', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='rendezvous', to='salon.salon')),
                ('service', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='rendezvous', to='services.service')),
            ],
            options={'ordering': ['date_heure']},
        ),
        migrations.AddIndex(
            model_name='rendezvous',
            index=models.Index(fields=['salon', 'date_heure'], name='rdv_salon_date_idx'),
        ),
    ]
