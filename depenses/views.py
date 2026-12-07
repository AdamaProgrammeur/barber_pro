from rest_framework import viewsets, permissions
from salon.models import UserSalon
from salon.permissions import IsSalonActive
from rest_framework.exceptions import PermissionDenied
from .models import Depense
from .serializers import DepenseSerializer


class DepenseViewSet(viewsets.ModelViewSet):
    serializer_class   = DepenseSerializer
    permission_classes = [permissions.IsAuthenticated, IsSalonActive]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        membership = UserSalon.objects.filter(user=request.user, actif=True).first()
        if not membership or membership.role not in {'admin', 'receptionniste'}:
            raise PermissionDenied('Les dépenses sont accessibles à l’administration et à la réception.')

    def get_queryset(self):
        user_salon = UserSalon.objects.filter(user=self.request.user, actif=True).first()
        if not user_salon:
            return Depense.objects.none()
        return Depense.objects.filter(salon=user_salon.salon)

    def perform_create(self, serializer):
        user_salon = UserSalon.objects.filter(user=self.request.user, actif=True).first()
        serializer.save(salon=user_salon.salon)
