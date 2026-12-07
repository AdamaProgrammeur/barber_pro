from django.db import models
from django.conf import settings
from file_attente.models import FileAttente


MODE_PAIEMENT_CHOICES = (
    ('ESPECE', 'Espèce'),
    ('ORANGE_MONEY', 'Orange Money'),
    ('MOOV', 'Moov Africa'),
)

STATUT_CHOICES = (
    ('EN_ATTENTE', 'En attente'),
    ('VALIDE', 'Validé'),
    ('ECHEC', 'Échec'),
    ('ANNULE', 'Annulé'),
)


class Paiement(models.Model):

    file_attente = models.ForeignKey(
        FileAttente,
        related_name='paiements',
        on_delete=models.CASCADE
    )

    enregistre_par = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='paiements_enregistres'
    )

    encaisseur_nom = models.CharField(max_length=200, blank=True)

    fournisseur_reference = models.CharField(max_length=120, blank=True, db_index=True)
    telephone_payeur = models.CharField(max_length=20, blank=True)
    message_fournisseur = models.CharField(max_length=500, blank=True)

    montant = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    mode_paiement = models.CharField(
        max_length=50,
        choices=MODE_PAIEMENT_CHOICES
    )

    statut = models.CharField(
        max_length=20,
        choices=STATUT_CHOICES,
        default='VALIDE'
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return (
            f"{self.file_attente.numero_ticket} - "
            f"{self.montant} FCFA"
        )
