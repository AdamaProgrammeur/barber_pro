from decimal import Decimal, InvalidOperation

from django.db.models import Sum

from rest_framework import serializers

from .models import Paiement, MODE_PAIEMENT_CHOICES


class FriendlyDecimalField(serializers.DecimalField):

    def to_internal_value(self, data):
        try:
            return super().to_internal_value(data)

        except (TypeError, ValueError, InvalidOperation):
            raise serializers.ValidationError(
                "Le montant doit être un nombre valide."
            )


class PaiementSerializer(serializers.ModelSerializer):

    montant = FriendlyDecimalField(
        max_digits=10,
        decimal_places=2
    )

    client_nom = serializers.SerializerMethodField()
    service_nom = serializers.SerializerMethodField()
    coiffeur_nom = serializers.SerializerMethodField()
    encaisseur_nom = serializers.SerializerMethodField()
    prix_service = serializers.SerializerMethodField()
    montant_paye = serializers.SerializerMethodField()
    reste = serializers.SerializerMethodField()
    commission_pourcentage = serializers.SerializerMethodField()
    commission_montant = serializers.SerializerMethodField()

    class Meta:
        model = Paiement

        fields = (
            'id',
            'file_attente',
            'client_nom',
            'service_nom',
            'coiffeur_nom',
            'encaisseur_nom',
            'prix_service',
            'montant',
            'montant_paye',
            'reste',
            'commission_pourcentage',
            'commission_montant',
            'mode_paiement',
            'statut',
            'telephone_payeur',
            'message_fournisseur',
            'created_at',
        )

        read_only_fields = (
            'id',
            'client_nom',
            'service_nom',
            'prix_service',
            'montant_paye',
            'reste',
            'statut',
            'telephone_payeur',
            'message_fournisseur',
            'created_at',
        )

    def get_client_nom(self, obj):
        return (
            f"{obj.file_attente.client.nom} "
            f"{obj.file_attente.client.prenom}"
        )

    def get_service_nom(self, obj):
        return obj.file_attente.services_noms

    def get_coiffeur_nom(self, obj):
        ticket = obj.file_attente
        if ticket.coiffeur_id:
            user = ticket.coiffeur.user
            return f"{user.first_name} {user.last_name}".strip() or user.username
        return ticket.coiffeur_nom or None

    def get_encaisseur_nom(self, obj):
        if obj.encaisseur_nom:
            return obj.encaisseur_nom
        if obj.enregistre_par_id:
            user = obj.enregistre_par
            return f"{user.first_name} {user.last_name}".strip() or user.username
        return None

    def get_prix_service(self, obj):
        return obj.file_attente.prix_total

    def get_montant_paye(self, obj):
        total = obj.file_attente.paiements.filter(statut='VALIDE').aggregate(
            total=Sum('montant')
        )['total']

        return total or Decimal('0.00')

    def get_reste(self, obj):
        total = self.get_montant_paye(obj)

        return max(
            obj.file_attente.prix_total - total,
            Decimal('0.00')
        )

    def get_commission_pourcentage(self, obj):
        coiffeur = obj.file_attente.coiffeur
        return coiffeur.pourcentage_commission if coiffeur else Decimal('0.00')

    def get_commission_montant(self, obj):
        if obj.statut != 'VALIDE':
            return Decimal('0.00')
        taux = self.get_commission_pourcentage(obj)
        return (obj.montant * taux / Decimal('100')).quantize(Decimal('0.01'))

    def validate_mode_paiement(self, value):

        if value not in dict(MODE_PAIEMENT_CHOICES):
            raise serializers.ValidationError(
                "Mode de paiement invalide."
            )

        return value

    def validate_montant(self, value):

        if value <= 0:
            raise serializers.ValidationError(
                "Le montant doit être supérieur à zéro."
            )

        return value
