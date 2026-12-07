from rest_framework import viewsets, permissions
from rest_framework.exceptions import PermissionDenied
from salon.models import UserSalon
from salon.permissions import IsSalonActive
from .models import Rendezvous
from .serializers import RendezvousSerializer


class RendezvousViewSet(viewsets.ModelViewSet):
    serializer_class = RendezvousSerializer
    permission_classes = [permissions.IsAuthenticated, IsSalonActive]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        membership = UserSalon.objects.filter(user=request.user, actif=True).first()
        if not membership or membership.role.lower() not in {'admin', 'receptionniste'}:
            raise PermissionDenied('Les rendez-vous sont accessibles à l’administration et à la réception.')

    def get_queryset(self):
        membership = UserSalon.objects.filter(user=self.request.user, actif=True).first()
        if not membership:
            return Rendezvous.objects.none()
        return Rendezvous.objects.filter(salon=membership.salon).select_related('client', 'service')

    def perform_create(self, serializer):
        membership = UserSalon.objects.filter(user=self.request.user, actif=True).first()
        if not membership or membership.role.lower() not in {'admin', 'receptionniste'}:
            raise PermissionDenied('La gestion des rendez-vous est réservée à l’administration et à la réception.')
        serializer.save(salon=membership.salon)

    def perform_update(self, serializer):
        membership = UserSalon.objects.filter(user=self.request.user, actif=True).first()
        if not membership or membership.role.lower() not in {'admin', 'receptionniste'}:
            raise PermissionDenied('La gestion des rendez-vous est réservée à l’administration et à la réception.')
        serializer.save()

    def perform_destroy(self, instance):
        membership = UserSalon.objects.filter(user=self.request.user, actif=True).first()
        if not membership or membership.role.lower() != 'admin':
            raise PermissionDenied('Seul l’administrateur peut supprimer un rendez-vous.')
        instance.delete()
