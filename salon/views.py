
from rest_framework import viewsets, permissions, status, generics
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import PermissionDenied

from django.http import Http404
from django.contrib.auth import get_user_model

from .models import UserSalon, Salon

from .serializers import (
    UserSalonSerializer,
    SalonSerializer
)

from .permissions import IsSalonActive, is_salon_active


User = get_user_model()


# ==========================================
# GESTION DES UTILISATEURS DU SALON
# ==========================================

class UserSalonViewSet(viewsets.ModelViewSet):

    serializer_class = UserSalonSerializer

    permission_classes = [
        permissions.IsAuthenticated,
        IsSalonActive
    ]

    def get_current_user_salon(self):

        salon_id = self.request.query_params.get("salon_id")

        queryset = UserSalon.objects.filter(
            user=self.request.user,
            actif=True
        ).select_related("salon")

        if salon_id:
            queryset = queryset.filter(salon_id=salon_id)

        return queryset.first()

    def check_admin_permission(self):

        user_salon = self.get_current_user_salon()

        if not user_salon:
            raise PermissionDenied("Salon introuvable.")

        if user_salon.role.lower() != "admin":
            raise PermissionDenied(
                "Seul l'administrateur peut gérer les utilisateurs."
            )

        return user_salon

    def get_queryset(self):

        user_salon = self.check_admin_permission()

        return UserSalon.objects.filter(
            salon=user_salon.salon
        ).select_related("user", "salon")

    def perform_create(self, serializer):

        user_salon = self.check_admin_permission()

        role = serializer.validated_data.get(
            "role",
            "employe"
        )

        if role.lower() == "admin":
            raise PermissionDenied(
                "Impossible de créer un autre administrateur."
            )

        serializer.save(
            salon=user_salon.salon
        )

    def perform_update(self, serializer):

        self.check_admin_permission()

        if serializer.instance.role.lower() == "admin":
            raise PermissionDenied(
                "Impossible de modifier le compte administrateur."
            )

        new_role = serializer.validated_data.get("role")

        if new_role and new_role.lower() == "admin":
            raise PermissionDenied(
                "Impossible d'attribuer le rôle administrateur."
            )

        serializer.save()

    def perform_destroy(self, instance):

        self.check_admin_permission()

        if instance.role.lower() == "admin":
            raise PermissionDenied(
                "Impossible de supprimer le compte administrateur."
            )

        # Conserver le lien pour préserver l'historique des tickets réalisés.
        instance.actif = False
        instance.save(update_fields=["actif"])


# ==========================================
# LISTE DES SALONS DE L'UTILISATEUR CONNECTÉ
# ==========================================

class UserSalonsListView(APIView):

    permission_classes = [
        permissions.IsAuthenticated
    ]

    def get(self, request):

        usersalons = UserSalon.objects.select_related(
            "salon"
        ).filter(
            user=request.user
        )

        salons = []

        for usersalon in usersalons:

            salon = usersalon.salon

            salons.append({

                "salon_id": salon.id,

                "nom": salon.nom,

                "status": salon.status,

                "paiement_effectue": salon.paiement_effectue,

                "role": usersalon.role,

                "can_use_app": is_salon_active(
                    request.user,
                    salon
                ),

            })

        return Response({
            "salons": salons
        })


# ==========================================
# PROFIL DU SALON
# ==========================================

class SalonProfileView(generics.RetrieveUpdateAPIView):

    serializer_class = SalonSerializer

    permission_classes = [
        permissions.IsAuthenticated,
        IsSalonActive
    ]

    def update(self, request, *args, **kwargs):
        membership = UserSalon.objects.filter(user=request.user, actif=True).first()
        if not membership or membership.role != 'admin':
            raise PermissionDenied('Seul l’administrateur du salon peut modifier ses paramètres.')
        return super().update(request, *args, **kwargs)

    def get_object(self):

        user_salon = UserSalon.objects.filter(
            user=self.request.user,
            actif=True
        ).select_related("salon").first()

        if not user_salon:
            raise Http404("Salon introuvable")

        return user_salon.salon


# ==========================================
# LOGO DU SALON
# ==========================================

class SalonLogoView(APIView):

    permission_classes = [
        permissions.IsAuthenticated,
        IsSalonActive
    ]

    def get(self, request):

        user_salon = UserSalon.objects.filter(
            user=request.user,
            actif=True
        ).select_related("salon").first()

        if not user_salon:

            return Response({
                "logo": None,
                "nom": "Salon"
            })

        salon = user_salon.salon

        return Response({

            "logo": (
                request.build_absolute_uri(salon.logo.url)
                if salon.logo else None
            ),

            "nom": salon.nom,
            "adresse": salon.adresse,
            "telephone": salon.telephone,

        })

    def post(self, request):

        user_salon = UserSalon.objects.filter(
            user=request.user,
            actif=True
        ).select_related("salon").first()

        if not user_salon:

            return Response(
                {"error": "Salon introuvable"},
                status=status.HTTP_404_NOT_FOUND
            )

        if user_salon.role != 'admin':
            raise PermissionDenied('Seul l’administrateur peut modifier le logo du salon.')

        salon = user_salon.salon

        logo = request.FILES.get("logo")

        if not logo:

            return Response(
                {"error": "Aucun fichier envoyé"},
                status=status.HTTP_400_BAD_REQUEST
            )

        salon.logo = logo
        salon.save()

        return Response({

            "message": "Logo enregistré avec succès",

            "logo": request.build_absolute_uri(
                salon.logo.url
            )

        }, status=status.HTTP_200_OK)


# ==========================================
# STATUT DU SALON
# ==========================================

class SalonStatusView(APIView):

    permission_classes = [
        permissions.IsAuthenticated
    ]

    def get(self, request):

        user_salon = UserSalon.objects.filter(
            user=request.user,
            actif=True,
        ).select_related("salon").first()

        if not user_salon:

            return Response(
                {"error": "Salon introuvable"},
                status=status.HTTP_404_NOT_FOUND
            )

        salon = user_salon.salon

        return Response({

            "salon_id": salon.id,

            "salon_nom": salon.nom,

            "status": salon.status,

            "paiement_effectue": salon.paiement_effectue,

            "can_use_app": is_salon_active(
                request.user,
                salon
            ),

            "message": (
                "Votre salon n'est pas encore validé par les administrateurs. "
                "Merci de patienter ou d'appeler BarberPro au +223 78746643."
            ),

            "contact": "+223 78746643"

        }, status=status.HTTP_200_OK)
