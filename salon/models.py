
from django.db import models
from django.conf import settings
from django.utils import timezone
from django.core.validators import MinValueValidator, MaxValueValidator

class Salon(models.Model):
    STATUS_PENDING = "pending"
    STATUS_APPROVED = "approved"
    STATUS_REJECTED = "rejected"

    STATUS_CHOICES = [
        (STATUS_PENDING, "En attente"),
        (STATUS_APPROVED, "Approuvé"),
        (STATUS_REJECTED, "Refusé"),
    ]

    nom = models.CharField(max_length=150)
    numero_salon = models.CharField(
        max_length=20,
        unique=True,
        blank=True,
        null=True
    )
    logo = models.ImageField(upload_to="logos/", blank=True, null=True)
    adresse = models.TextField(blank=True)
    telephone = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    localisation = models.URLField(blank=True)
    max_postes = models.PositiveIntegerField(default=1)
    date_creation = models.DateTimeField(auto_now_add=True)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING
    )
    paiement_effectue = models.BooleanField(default=False)

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)

        if not self.numero_salon:
            self.numero_salon = f"SAL-{self.pk:03d}"
            type(self).objects.filter(pk=self.pk).update(
                numero_salon=self.numero_salon
            )

    def __str__(self):
        return str(self.nom) if self.nom else "Salon sans nom"


class UserSalon(models.Model):

    ROLE_CHOICES = [
        ("admin", "Admin"),
        ("gerant", "Gérant"),
        ("receptionniste", "Réceptionniste"),
        ("employe", "Employé / Barbier"),
        ("coiffeur", "Coiffeur"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE
    )

    salon = models.ForeignKey(
        Salon,
        on_delete=models.CASCADE,
        related_name="membres"
    )

    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        default="employe"
    )

    date_ajout = models.DateTimeField(
    default=timezone.now
    )

    actif = models.BooleanField(default=True)

    pourcentage_commission = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Pourcentage reversé au coiffeur sur les paiements de ses prestations.",
    )

    class Meta:
        unique_together = ("user", "salon")

    def __str__(self):
        user_label = getattr(self.user, 'username', str(self.user))
        salon_label = getattr(self.salon, 'nom', "Salon inconnu")
        return f"{user_label} - {salon_label} ({self.role})"


class VersementCoiffeur(models.Model):
    coiffeur = models.ForeignKey(
        UserSalon, on_delete=models.PROTECT, related_name="versements_commission"
    )
    montant = models.DecimalField(max_digits=10, decimal_places=2)
    enregistre_par = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    date_versement = models.DateTimeField(default=timezone.now)
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-date_versement"]

    def __str__(self):
        return f"Versement {self.montant} FCFA — {self.coiffeur}"
