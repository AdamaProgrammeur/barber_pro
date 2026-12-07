from rest_framework import serializers
from django.db import transaction
from django.db.models import Q
from .models import FileAttente
from salon.models import UserSalon
from decimal import Decimal
from services.models import Service


class FileAttenteSerializer(serializers.ModelSerializer):

    services = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=Service.objects.all(),
        required=False,
        write_only=True,
    )

    service = serializers.PrimaryKeyRelatedField(
        queryset=Service.objects.all(),
        required=False,
    )

    client_name = serializers.CharField(
        source='client.nom',
        read_only=True
    )

    client_prenom = serializers.CharField(
        source='client.prenom',
        read_only=True
    )

    service_name = serializers.SerializerMethodField()

    service_prix = serializers.SerializerMethodField()

    service_duree = serializers.SerializerMethodField()

    coiffeur_nom = serializers.SerializerMethodField()

    paiement_info = serializers.SerializerMethodField()

    position_file = serializers.SerializerMethodField()

    class Meta:
        model = FileAttente
        fields = (
            'id', 'client', 'service', 'services', 'salon', 'numero_ticket', 'statut', 'rang',
            'heure_arrivee', 'heure_debut', 'heure_fin',
            'client_name', 'client_prenom', 'service_name', 'service_prix',
            'service_duree', 'paiement_info', 'position_file',
            'coiffeur', 'coiffeur_nom',
        )

        read_only_fields = (
            'numero_ticket',
            'statut',
            'heure_arrivee',
            'heure_debut',
            'heure_fin',
            'rang',
            'salon',
        )

    def get_paiement_info(self, obj):

        paiements = obj.paiements.filter(statut='VALIDE').order_by('-created_at')

        montant_paye = sum(
            (p.montant for p in paiements),
            Decimal('0.00')
        )

        prix_service = obj.prix_total

        reste = max(
            prix_service - montant_paye,
            Decimal('0.00')
        )

        return {
            'montant_paye': montant_paye,
            'reste': reste,
            'statut': (
                'PAYE' if reste == 0
                else 'PARTIEL' if montant_paye > 0
                else 'NON_PAYE'
            ),
            'mode_paiement': (
                paiements.first().mode_paiement
                if paiements.exists()
                else None
            )
        }

    def get_service_name(self, obj):
        return obj.services_noms

    def get_service_prix(self, obj):
        return obj.prix_total

    def get_service_duree(self, obj):
        return obj.duree_totale

    def get_coiffeur_nom(self, obj):
        if obj.coiffeur_id:
            user = obj.coiffeur.user
            return f"{user.first_name} {user.last_name}".strip() or user.username
        return obj.coiffeur_nom or None

    def get_position_file(self, obj):

        if obj.statut != 'EN_ATTENTE':
            return None

        return FileAttente.objects.filter(
            salon=obj.salon,
            statut='EN_ATTENTE',
        ).filter(
            Q(heure_arrivee__lt=obj.heure_arrivee) |
            Q(heure_arrivee=obj.heure_arrivee, id__lte=obj.id)
        ).count()

    def validate(self, data):

        client = data.get('client')
        services = data.get('services')
        service = data.get('service')
        if services:
            if len({item.pk for item in services}) != len(services):
                raise serializers.ValidationError({'services': 'Une prestation ne peut être sélectionnée qu’une fois.'})
            service = service or services[0]
        elif service:
            services = [service]
        elif self.instance:
            services = self.instance.services_selectionnes
            service = self.instance.service

        if not client:
            raise serializers.ValidationError({
                'client': 'Le client est obligatoire.'
            })

        if not services or not service:
            raise serializers.ValidationError({
                'services': 'Sélectionne au moins une prestation.'
            })
        data['service'] = service
        data['services'] = services

        user = self.context['request'].user

        user_salon = UserSalon.objects.filter(
            user=user,
            actif=True,
        ).first()

        if not user_salon:
            raise serializers.ValidationError(
                "Aucun salon associé à cet utilisateur."
            )

        if any(item.salon_id != user_salon.salon_id for item in services):
            raise serializers.ValidationError({
                'services': 'Toutes les prestations doivent appartenir à votre salon.'
            })

        coiffeur = data.get('coiffeur')
        if not coiffeur and not (self.instance and self.instance.coiffeur_id):
            raise serializers.ValidationError({
                'coiffeur': 'Choisis le coiffeur qui réalisera cette prestation.'
            })
        if coiffeur and (
            coiffeur.salon_id != user_salon.salon_id
            or not coiffeur.actif
            or coiffeur.role not in {'coiffeur', 'employe'}
            or not coiffeur.user.is_active
        ):
            raise serializers.ValidationError({
                'coiffeur': 'Choisis un coiffeur actif de ton salon.'
            })

        if client.salon_id != user_salon.salon_id:
            raise serializers.ValidationError({
                'client': 'Ce client n’appartient pas à votre salon.'
            })

        existe = FileAttente.objects.filter(
            salon=user_salon.salon,
            client=client,
            statut__in=['EN_ATTENTE', 'EN_COURS']
        )

        if self.instance:
            existe = existe.exclude(pk=self.instance.pk)

        if existe.exists():
            raise serializers.ValidationError(
                "Ce client possède déjà un ticket actif dans ce salon."
            )

        return data

    @transaction.atomic
    def create(self, validated_data):

        client = validated_data['client']
        services = validated_data.pop('services')
        service = services[0]
        validated_data['service'] = service

        from salon.models import UserSalon

        user_salon = UserSalon.objects.get(
            user=self.context['request'].user,
            actif=True,
        )

        salon = user_salon.salon

        # Verrouiller le salon pour sécuriser la création
        from salon.models import Salon

        Salon.objects.select_for_update().get(pk=salon.pk)

        existe = FileAttente.objects.filter(
            salon=salon,
            client=client,
            statut__in=['EN_ATTENTE', 'EN_COURS']
        ).exists()

        if existe:
            raise serializers.ValidationError(
                "Ce client possède déjà un ticket actif."
            )

        dernier_rang = FileAttente.objects.filter(
            salon=salon,
            statut='EN_ATTENTE'
        ).count()

        validated_data['salon'] = salon
        validated_data['rang'] = dernier_rang + 1
        validated_data['statut'] = 'EN_ATTENTE'
        coiffeur = validated_data.get('coiffeur')
        if coiffeur:
            user = coiffeur.user
            validated_data['coiffeur_nom'] = f"{user.first_name} {user.last_name}".strip() or user.username
            validated_data['commission_pourcentage'] = coiffeur.pourcentage_commission

        # Aucun paiement obligatoire
        ticket = FileAttente.objects.create(**validated_data)
        ticket.services.set(services)

        return ticket

    @transaction.atomic
    def update(self, instance, validated_data):
        services = validated_data.pop('services', None)
        if services is not None:
            validated_data['service'] = services[0]
        instance = super().update(instance, validated_data)
        if services is not None:
            instance.services.set(services)
        return instance
