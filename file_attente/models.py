from django.db import models, transaction
from django.db.models import Q
from salon.models import Salon
from clients.models import Client
from services.models import Service
from decimal import Decimal


STATUT_CHOICES = (
    ('EN_ATTENTE', 'En attente'),
    ('EN_COURS', 'En cours'),
    ('TERMINE', 'Terminé'),
    ('ABSENT', 'Absent'),
)


class FileAttente(models.Model):

    client = models.ForeignKey(
        Client,
        on_delete=models.CASCADE
    )

    service = models.ForeignKey(
        Service,
        on_delete=models.CASCADE
    )

    services = models.ManyToManyField(
        Service,
        related_name='tickets_multiprestations',
        blank=True,
    )

    salon = models.ForeignKey(
        Salon,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="file_attente"
    )

    coiffeur = models.ForeignKey(
        'salon.UserSalon',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='prestations_realisees'
    )

    coiffeur_nom = models.CharField(max_length=200, blank=True)

    commission_pourcentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        help_text="Taux de commission figé à la création du ticket.",
    )

    numero_ticket = models.CharField(
        max_length=20,
        blank=True,
        editable=False
    )

    statut = models.CharField(
        max_length=20,
        choices=STATUT_CHOICES,
        default='EN_ATTENTE'
    )

    rang = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    heure_arrivee = models.DateTimeField(
        auto_now_add=True
    )

    heure_debut = models.DateTimeField(
        null=True,
        blank=True
    )

    heure_fin = models.DateTimeField(
        null=True,
        blank=True
    )

    class Meta:
        ordering = ['heure_arrivee', 'id']
        constraints = [
            models.UniqueConstraint(
                fields=['salon', 'numero_ticket'],
                condition=~Q(numero_ticket=''),
                name='unique_ticket_par_salon'
            )
        ]

    def save(self, *args, **kwargs):

        # Déterminer automatiquement le salon du service
        if not self.salon_id and self.service_id:
            self.salon = self.service.salon

        # Génération du numéro uniquement à la création
        if not self.pk and not self.numero_ticket:

            if not self.salon_id:
                raise ValueError(
                    "Un ticket doit obligatoirement être associé à un salon."
                )

            with transaction.atomic():

                # Verrouiller le salon pendant la génération
                Salon.objects.select_for_update().get(
                    pk=self.salon_id
                )

                tickets = FileAttente.objects.filter(
                    salon=self.salon
                ).values_list('numero_ticket', flat=True)

                numeros = []

                for numero in tickets:
                    if numero.startswith('A') and numero[1:].isdigit():
                        numeros.append(int(numero[1:]))

                prochain_numero = max(numeros, default=0) + 1

                self.numero_ticket = f"A{prochain_numero:03d}"

                super().save(*args, **kwargs)

                return

        super().save(*args, **kwargs)

    def __str__(self):
        services = self.services_selectionnes
        services_nom = ' + '.join(service.nom for service in services)
        return (
            f"{self.numero_ticket} - "
            f"{self.client.nom} - "
            f"{services_nom} ({self.statut})"
        )

    @property
    def services_selectionnes(self):
        if not self.pk:
            return [self.service] if self.service_id else []
        services = list(self.services.all())
        return services or [self.service]

    @property
    def prix_total(self):
        return sum((service.prix for service in self.services_selectionnes), start=0)

    @property
    def duree_totale(self):
        return sum((service.duree_estimee for service in self.services_selectionnes), start=0)

    @property
    def services_noms(self):
        return ' + '.join(service.nom for service in self.services_selectionnes)
