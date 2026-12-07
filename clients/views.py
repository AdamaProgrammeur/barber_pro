from rest_framework import viewsets, permissions
from rest_framework.exceptions import PermissionDenied
from .models import Client
from .serializers import ClientSerializer
from salon.models import UserSalon
from salon.permissions import IsSalonActive


class TicketClientAccess(permissions.BasePermission):
    """Le propriétaire et la réception choisissent/créent des clients pour les tickets."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        membership = UserSalon.objects.filter(
            user=request.user,
            actif=True,
        ).first()
        return bool(
            membership
            and membership.role.lower() in {"admin", "receptionniste"}
            and getattr(view, "action", None) in {"list", "create"}
        )


class ClientViewSet(viewsets.ModelViewSet):
    serializer_class = ClientSerializer
    permission_classes = [permissions.IsAuthenticated, IsSalonActive, TicketClientAccess]

    def get_queryset(self):
        """
        Filtrer uniquement les clients du salon de l'utilisateur connecté.
        """
        user_salon = UserSalon.objects.filter(user=self.request.user, actif=True).first()
        if user_salon:
            return Client.objects.filter(salon=user_salon.salon).order_by('id')
        return Client.objects.none()

    def perform_create(self, serializer):
        """Créer le client dans le salon de l'utilisateur connecté."""
        user_salon = UserSalon.objects.filter(
            user=self.request.user,
            actif=True,
            role__in=['admin', 'receptionniste']
        ).select_related('salon').first()
        if not user_salon:
            raise PermissionDenied("La création d'un client pour un ticket est réservée à la réception du salon.")
        serializer.save(salon=user_salon.salon)

    def perform_update(self, serializer):
        """
        S'assurer que le salon du client reste celui du salon de l'admin.
        """
        user_salon = UserSalon.objects.filter(user=self.request.user, role='admin').first()
        if not user_salon:
            raise permissions.PermissionDenied("Vous n'êtes pas admin dans un salon.")
        serializer.save(salon=user_salon.salon)

    def perform_destroy(self, instance):
        """
        Vérifier que seul un admin du salon peut supprimer un client.
        """
        user_salon = UserSalon.objects.filter(user=self.request.user, role='admin').first()
        if not user_salon or instance.salon != user_salon.salon:
            raise permissions.PermissionDenied("Vous ne pouvez pas supprimer ce client.")
        instance.delete()
