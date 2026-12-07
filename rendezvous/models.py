from django.db import models
from django.core.exceptions import ValidationError
from salon.models import Salon
from clients.models import Client
from services.models import Service


class Rendezvous(models.Model):
    EN_ATTENTE = 'EN_ATTENTE'
    CONFIRME = 'CONFIRME'
    TERMINE = 'TERMINE'
    ANNULE = 'ANNULE'
    STATUTS = [
        (EN_ATTENTE, 'En attente'),
        (CONFIRME, 'Confirmé'),
        (TERMINE, 'Terminé'),
        (ANNULE, 'Annulé'),
    ]

    salon = models.ForeignKey(Salon, on_delete=models.CASCADE, related_name='rendezvous')
    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name='rendezvous')
    service = models.ForeignKey(Service, on_delete=models.PROTECT, related_name='rendezvous')
    date_heure = models.DateTimeField()
    statut = models.CharField(max_length=12, choices=STATUTS, default=EN_ATTENTE)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['date_heure']
        indexes = [models.Index(fields=['salon', 'date_heure'])]

    def clean(self):
        if self.client_id and self.service_id and self.salon_id:
            if self.client.salon_id != self.salon_id or self.service.salon_id != self.salon_id:
                raise ValidationError('Le client et le service doivent appartenir au salon.')

    def __str__(self):
        return f'{self.client} — {self.service} ({self.date_heure:%d/%m/%Y %H:%M})'
