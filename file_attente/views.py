from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.shortcuts import render, get_object_or_404

from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied

from .models import FileAttente
from .serializers import FileAttenteSerializer

from salon.models import UserSalon, Salon
from salon.permissions import IsSalonActive


# ==========================================
# PERMISSIONS
# ==========================================

class SalonQueuePermission(permissions.BasePermission):

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False

        membership = UserSalon.objects.filter(
            user=request.user,
            actif=True,
        ).first()
        if not membership:
            return False

        role = membership.role.lower()
        action = getattr(view, 'action', None)
        if action == 'create':
            return role in {'admin', 'receptionniste'}
        if action in {'list', 'retrieve', 'client_actuel', 'en_attente', 'capacite', None}:
            return role in {'admin', 'receptionniste', 'employe', 'coiffeur'}
        if action == 'coiffeurs':
            return role in {'admin', 'receptionniste'}
        if action == 'appeler':
            return role in {'admin', 'receptionniste'}
        # Les transitions sont autorisées pour l'équipe du salon;
        # les vues d'action vérifient ensuite le ticket et son coiffeur.
        return False


def synchroniser_file(salon):
    """Met à jour les rangs des tickets encore en attente."""
    with transaction.atomic():
        Salon.objects.select_for_update().get(pk=salon.pk)
        for rang, ticket in enumerate(
            FileAttente.objects.filter(
                salon=salon,
                statut='EN_ATTENTE'
            ).order_by('heure_arrivee', 'id'),
            start=1,
        ):
            if ticket.rang != rang:
                FileAttente.objects.filter(pk=ticket.pk).update(rang=rang)


# ==========================================
# GESTION DE LA FILE D'ATTENTE
# ==========================================

class FileAttenteViewSet(viewsets.ModelViewSet):

    serializer_class = FileAttenteSerializer

    def get_permissions(self):
        return [
            permissions.IsAuthenticated(),
            IsSalonActive(),
            SalonQueuePermission()
        ]

    def get_salon(self):
        user_salon = UserSalon.objects.filter(
            user=self.request.user,
            actif=True,
        ).select_related('salon').first()

        if not user_salon:
            return None

        return user_salon.salon

    def get_queryset(self):

        salon = self.get_salon()

        if not salon:
            return FileAttente.objects.none()

        if getattr(self, 'action', None) in {'list', 'client_actuel', 'en_attente'}:
            synchroniser_file(salon)

        queryset = (
            FileAttente.objects
            .filter(salon=salon)
            .select_related(
                'client',
                'service',
                'salon',
                'coiffeur__user'
            )
            .prefetch_related('paiements')
            .order_by('heure_arrivee', 'id')
        )
        membership = UserSalon.objects.filter(
            user=self.request.user, salon=salon, actif=True
        ).first()
        if membership and membership.role in {'coiffeur', 'employe'}:
            queryset = queryset.filter(coiffeur=membership)
        return queryset

    def perform_create(self, serializer):

        salon = self.get_salon()

        if not salon:
            raise PermissionDenied(
                "Aucun salon associé à cet utilisateur."
            )

        service = serializer.validated_data.get('service')

        if service.salon_id != salon.id:
            raise PermissionDenied(
                "Le service doit appartenir à votre salon."
            )

        ticket = serializer.save(salon=salon)
        synchroniser_file(salon)
        ticket.refresh_from_db()

    @action(detail=False, methods=['get'], url_path='coiffeurs')
    def coiffeurs(self, request):
        salon = self.get_salon()
        if not salon:
            return Response({'detail': 'Aucun salon associé.'}, status=status.HTTP_400_BAD_REQUEST)

        membres = UserSalon.objects.filter(
            salon=salon,
            actif=True,
            user__is_active=True,
            role__in=['coiffeur', 'employe'],
        ).select_related('user').order_by('user__first_name', 'user__last_name', 'user__username')

        return Response([
            {
                'id': membre.id,
                'nom': f"{membre.user.first_name} {membre.user.last_name}".strip() or membre.user.username,
                'role': membre.role,
            }
            for membre in membres
        ])

    @action(detail=False, methods=['get'], url_path='capacite')
    def capacite(self, request):
        salon = self.get_salon()
        if not salon:
            return Response({'detail': 'Aucun salon associé.'}, status=status.HTTP_400_BAD_REQUEST)
        postes_occupees = FileAttente.objects.filter(salon=salon, statut='EN_COURS').count()
        postes_total = max(1, salon.max_postes or 1)
        return Response({
            'postes_total': postes_total,
            'postes_occupees': postes_occupees,
            'postes_libres': max(0, postes_total - postes_occupees),
        })

    # ======================================
    # APPELER LE CLIENT SUIVANT
    # ======================================

    @action(
        detail=False,
        methods=['post'],
        url_path='appeler-suivant'
    )
    def appeler_suivant(self, request):

        salon = self.get_salon()

        if not salon:
            return Response(
                {'detail': 'Aucun salon associé.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        with transaction.atomic():

            # Verrouillage du salon pour coordonner les appels.
            Salon.objects.select_for_update().get(pk=salon.pk)

            en_cours = FileAttente.objects.filter(
                salon=salon,
                statut='EN_COURS'
            ).first()

            if en_cours:
                return Response(
                    {
                        'detail': 'Un client est déjà en cours de service.',
                        'client_actuel': self.get_serializer(en_cours).data
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            ticket = (
                FileAttente.objects
                .filter(
                    salon=salon,
                    statut='EN_ATTENTE'
                )
                .order_by('heure_arrivee', 'id')
                .first()
            )

            if not ticket:
                return Response(
                    {'detail': 'Aucun client en attente.'},
                    status=status.HTTP_404_NOT_FOUND
                )

            ticket.statut = 'EN_COURS'
            ticket.heure_debut = timezone.now()

            ticket.save(update_fields=['statut', 'heure_debut'])

        return Response(
            self.get_serializer(ticket).data,
            status=status.HTTP_200_OK
        )

    # ======================================
    # APPELER LE CLIENT SUIVANT
    # ======================================

    @action(
        detail=True,
        methods=['post'],
        url_path='appeler'
    )
    def appeler(self, request, pk=None):

        salon = self.get_salon()

        if not salon:
            return Response(
                {'detail': 'Aucun salon associé.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        with transaction.atomic():

            Salon.objects.select_for_update().get(pk=salon.pk)

            membre = UserSalon.objects.filter(
                user=request.user, salon=salon, actif=True,
                role__in=['coiffeur', 'employe'],
            ).first()
            manager = UserSalon.objects.filter(
                user=request.user, salon=salon, actif=True,
                role__in=['admin', 'receptionniste'],
            ).exists()
            if not membre and not manager:
                raise PermissionDenied('Tu ne peux pas appeler ce client.')

            tickets = FileAttente.objects.select_for_update().filter(pk=pk, salon=salon)
            if membre:
                tickets = tickets.filter(coiffeur=membre)
            ticket = get_object_or_404(tickets)

            if ticket.statut != 'EN_ATTENTE':
                return Response(
                    {'detail': 'Ce ticket ne peut pas être appelé.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            autre_client = FileAttente.objects.filter(
                salon=salon,
                coiffeur=ticket.coiffeur,
                statut='EN_COURS',
            ).exclude(pk=ticket.pk).exists()

            if autre_client:
                return Response(
                    {
                        'detail': 'Ce coiffeur a déjà un client appelé.'
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            postes_occupees = FileAttente.objects.filter(
                salon=salon, statut='EN_COURS'
            ).count()
            if postes_occupees >= max(1, salon.max_postes or 1):
                return Response(
                    {'detail': 'Tous les postes sont occupés pour le moment.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            ticket.statut = 'EN_COURS'
            ticket.heure_debut = timezone.now()
            ticket.rang = None

            ticket.save(
                update_fields=['statut', 'heure_debut', 'rang']
            )

        return Response(
            self.get_serializer(ticket).data,
            status=status.HTTP_200_OK
        )

    # ======================================
    # MARQUER UN CLIENT ABSENT
    # ======================================

    @action(
        detail=True,
        methods=['post'],
        url_path='absent'
    )
    def absent(self, request, pk=None):

        salon = self.get_salon()

        if not salon:
            return Response(
                {'detail': 'Aucun salon associé.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        with transaction.atomic():

            Salon.objects.select_for_update().get(pk=salon.pk)

            ticket = get_object_or_404(
                FileAttente.objects.select_for_update(),
                pk=pk,
                salon=salon
            )

            if ticket.statut != 'EN_ATTENTE':
                return Response(
                    {
                        'detail': 'Seuls les clients en attente peuvent être marqués absents.'
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            ticket.statut = 'ABSENT'
            ticket.save(update_fields=['statut'])

        return Response({
            'message': 'Client marqué absent.',
            'ticket': self.get_serializer(ticket).data
        })

    # ======================================
    # TERMINER UN SERVICE
    # ======================================

    @action(
        detail=True,
        methods=['post'],
        url_path='terminer'
    )
    def terminer(self, request, pk=None):

        salon = self.get_salon()

        if not salon:
            return Response(
                {'detail': 'Aucun salon associé.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        with transaction.atomic():

            Salon.objects.select_for_update().get(pk=salon.pk)

            ticket = get_object_or_404(
                FileAttente.objects.select_for_update(),
                pk=pk,
                salon=salon
            )

            membre = UserSalon.objects.filter(
                user=request.user, salon=salon, actif=True,
                role__in=['coiffeur', 'employe'],
            ).first()
            if membre and ticket.coiffeur_id != membre.id:
                raise PermissionDenied('Tu peux terminer uniquement les prestations qui te sont attribuées.')

            if ticket.statut != 'EN_COURS':
                return Response(
                    {
                        'detail': 'Ce client n’est pas en cours de service.'
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            ticket.statut = 'TERMINE'
            ticket.heure_fin = timezone.now()

            ticket.save(
                update_fields=['statut', 'heure_fin']
            )

            synchroniser_file(salon)

        return Response({
            'message': 'Service terminé avec succès.',
            'ticket': self.get_serializer(ticket).data
        })

    # ======================================
    # CLIENT ACTUEL
    # ======================================

    @action(
        detail=False,
        methods=['get'],
        url_path='client-actuel'
    )
    def client_actuel(self, request):

        ticket = self.get_queryset().filter(
            statut='EN_COURS'
        ).first()

        if not ticket:
            return Response({
                'message': 'Aucun client actuellement en service.'
            })

        return Response(
            self.get_serializer(ticket).data
        )

    # ======================================
    # CLIENTS EN ATTENTE DU JOUR
    # ======================================

    @action(
        detail=False,
        methods=['get'],
        url_path='en-attente'
    )
    def en_attente(self, request):

        aujourd_hui = timezone.localdate()

        tickets = self.get_queryset().filter(
            statut='EN_ATTENTE',
            heure_arrivee__date=aujourd_hui
        )

        return Response(
            self.get_serializer(tickets, many=True).data
        )


# ==========================================
# IMPRESSION DU TICKET
# ==========================================

@api_view(['GET'])
@permission_classes([
    permissions.IsAuthenticated,
    IsSalonActive,
    SalonQueuePermission
])
def imprimer_ticket(request, pk):

    # Récupérer le salon de l'utilisateur connecté
    user_salon = UserSalon.objects.filter(
        user=request.user,
        actif=True,
    ).select_related('salon').first()

    if not user_salon:
        return Response(
            {'detail': 'Aucun salon associé à cet utilisateur.'},
            status=status.HTTP_403_FORBIDDEN
        )

    salon = user_salon.salon

    # Récupérer le ticket appartenant au salon
    tickets = FileAttente.objects.select_related(
            'client',
            'service',
            'salon'
        )
    if user_salon.role in {'coiffeur', 'employe'}:
        tickets = tickets.filter(coiffeur=user_salon)
    ticket = get_object_or_404(
        tickets,
        pk=pk,
        salon=salon
    )

    # Calculer la position du client dans la file
    position = None

    if ticket.statut == 'EN_ATTENTE':

        position = FileAttente.objects.filter(
            salon=salon,
            statut='EN_ATTENTE'
        ).filter(
            Q(heure_arrivee__lt=ticket.heure_arrivee) |
            Q(
                heure_arrivee=ticket.heure_arrivee,
                id__lt=ticket.id
            )
        ).count() + 1

    # Afficher le ticket imprimable
    return render(
        request,
        'file/imprimer_ticket.html',
        {
            'ticket': ticket,
            'position': position,
            'logo_url': request.build_absolute_uri(ticket.salon.logo.url)
            if ticket.salon and ticket.salon.logo else None,
        }
    )
