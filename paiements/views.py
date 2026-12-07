from decimal import Decimal
import hashlib
import hmac
import json
import os
import re
import uuid

from django.db import transaction
from django.db.models import Q, Sum, Count, F, Value, DecimalField, ExpressionWrapper
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Paiement
from .serializers import PaiementSerializer

from file_attente.models import FileAttente
from salon.models import UserSalon, VersementCoiffeur
from salon.permissions import IsSalonActive
from . import paydunya


def _cloturer_ticket_si_regle(ticket):
    """Clôture un ticket appelé quand tous les paiements sont validés."""
    with transaction.atomic():
        ticket = FileAttente.objects.select_for_update().select_related('service').get(pk=ticket.pk)
        if ticket.statut != 'EN_COURS':
            return
        montant_paye = ticket.paiements.filter(statut='VALIDE').aggregate(
            total=Sum('montant')
        )['total'] or Decimal('0.00')
        if montant_paye >= ticket.prix_total:
            ticket.statut = 'TERMINE'
            ticket.heure_fin = timezone.now()
            ticket.save(update_fields=['statut', 'heure_fin'])


def _update_from_provider(paiement, payload):
    data = payload.get('data') if isinstance(payload.get('data'), dict) else payload
    invoice = data.get('invoice') if isinstance(data.get('invoice'), dict) else {}
    token = data.get('token') or invoice.get('token')
    amount = data.get('total_amount') or invoice.get('total_amount')
    if token and token != paiement.fournisseur_reference:
        return False
    if amount is not None and Decimal(str(amount)) != paiement.montant:
        return False
    provider_status = str(data.get('status') or invoice.get('status') or '').upper()
    status_map = {'COMPLETED': 'VALIDE', 'PENDING': 'EN_ATTENTE', 'FAILED': 'ECHEC', 'CANCELLED': 'ANNULE', 'CANCELED': 'ANNULE'}
    next_status = status_map.get(provider_status)
    if next_status and paiement.statut == 'EN_ATTENTE':
        paiement.statut = next_status
        paiement.message_fournisseur = str(data.get('response_text') or provider_status)[:500]
        paiement.save(update_fields=['statut', 'message_fournisseur'])
    if paiement.statut == 'VALIDE':
        _cloturer_ticket_si_regle(paiement.file_attente)
    return True


@csrf_exempt
def paydunya_callback(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Méthode non autorisée.'}, status=405)
    raw_data = request.POST.get('data')
    if raw_data is None:
        try:
            raw_data = json.loads(request.body.decode('utf-8')).get('data')
        except (ValueError, UnicodeDecodeError, AttributeError):
            return JsonResponse({'error': 'Notification invalide.'}, status=400)
    if isinstance(raw_data, str):
        try:
            data = json.loads(raw_data)
        except ValueError:
            return JsonResponse({'error': 'Notification invalide.'}, status=400)
    elif isinstance(raw_data, dict):
        data = raw_data
    else:
        return JsonResponse({'error': 'Notification invalide.'}, status=400)

    master_key = os.getenv('PAYDUNYA_MASTER_KEY', '')
    expected_hash = hashlib.sha512(master_key.encode('utf-8')).hexdigest() if master_key else ''
    if not expected_hash or not hmac.compare_digest(str(data.get('hash', '')), expected_hash):
        return JsonResponse({'error': 'Signature invalide.'}, status=403)
    token = data.get('token')
    if not token:
        return JsonResponse({'error': 'Référence de paiement absente.'}, status=400)
    paiement = Paiement.objects.filter(fournisseur_reference=token).first()
    if not paiement:
        return JsonResponse({'error': 'Paiement inconnu.'}, status=404)
    if not _update_from_provider(paiement, {'data': data}):
        return JsonResponse({'error': 'Le montant ou la référence ne correspond pas.'}, status=400)
    return JsonResponse({'received': True})


class ReceptionnisteOrAdminPermission(permissions.BasePermission):

    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated
        )


class PaiementViewSet(viewsets.ModelViewSet):

    serializer_class = PaiementSerializer

    permission_classes = [
        IsSalonActive,
        ReceptionnisteOrAdminPermission
    ]

    # ================= SALONS AUTORISÉS =================

    def get_salons_ids(self):
        return UserSalon.objects.filter(
            user=self.request.user,
            actif=True,
            role__in=['receptionniste', 'admin']
        ).values_list('salon_id', flat=True)

    # ================= HISTORIQUE PAIEMENTS =================

    def get_queryset(self):

        salons_ids = self.get_salons_ids()

        return Paiement.objects.filter(
            Q(file_attente__salon_id__in=salons_ids) |
            Q(file_attente__service__salon_id__in=salons_ids)
        ).select_related(
            'file_attente',
            'file_attente__client',
            'file_attente__service',
            'file_attente__coiffeur__user',
            'enregistre_par'
        ).distinct()

    # ================= FILES AUTORISÉES =================

    def get_files_queryset(self):

        salons_ids = self.get_salons_ids()

        return FileAttente.objects.filter(
            Q(salon_id__in=salons_ids) |
            Q(service__salon_id__in=salons_ids)
        ).select_related(
            'salon',
            'client',
            'service'
        ).distinct()

    @action(detail=False, methods=['post'], url_path='initier-mobile')
    def initier_mobile(self, request):
        """Lance une demande SoftPay; le paiement reste en attente du callback."""
        file_id = request.data.get('file_attente')
        mode = request.data.get('mode_paiement')
        phone = re.sub(r'[^0-9]', '', str(request.data.get('telephone', '')))
        email = str(request.data.get('email', '')).strip()
        try:
            montant = Decimal(str(request.data.get('montant', '')))
        except Exception:
            return Response({'error': 'Montant invalide.'}, status=status.HTTP_400_BAD_REQUEST)
        if mode not in ('ORANGE_MONEY', 'MOOV'):
            return Response({'error': 'Choisissez Orange Money ou Moov Africa.'}, status=status.HTTP_400_BAD_REQUEST)
        if phone.startswith('223') and len(phone) == 11:
            phone = phone[3:]
        if len(phone) != 8:
            return Response({'error': 'Saisissez un numéro malien de 8 chiffres.'}, status=status.HTTP_400_BAD_REQUEST)
        if '@' not in email or '.' not in email.rsplit('@', 1)[-1]:
            return Response({'error': 'Saisissez une adresse e-mail valide pour le reçu de paiement.'}, status=status.HTTP_400_BAD_REQUEST)
        if montant <= 0 or montant != montant.to_integral_value():
            return Response({'error': 'Le montant doit être un nombre entier de FCFA supérieur à zéro.'}, status=status.HTTP_400_BAD_REQUEST)
        if not file_id:
            return Response({'error': 'Le ticket client est obligatoire.'}, status=status.HTTP_400_BAD_REQUEST)

        file = get_object_or_404(self.get_files_queryset(), pk=file_id)
        prix = file.prix_total
        paye = file.paiements.filter(statut='VALIDE').aggregate(total=Sum('montant'))['total'] or Decimal('0.00')
        en_attente = file.paiements.filter(statut='EN_ATTENTE').aggregate(total=Sum('montant'))['total'] or Decimal('0.00')
        reste_disponible = prix - paye - en_attente
        if montant > reste_disponible:
            return Response({'error': f'Montant trop élevé. Solde disponible pour une nouvelle demande : {max(reste_disponible, Decimal("0"))} FCFA.'}, status=status.HTTP_400_BAD_REQUEST)

        client_nom = f'{file.client.prenom} {file.client.nom}'.strip()
        reference = uuid.uuid4().hex
        callback_url = os.getenv('PAYDUNYA_CALLBACK_URL', '').strip()
        if not callback_url.startswith('https://'):
            return Response({'error': 'Configurez PAYDUNYA_CALLBACK_URL avec une adresse HTTPS publique pour recevoir les confirmations.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        try:
            invoice = paydunya.create_invoice(
                amount=montant, description=f'{file.services_noms} — ticket {file.numero_ticket}',
                customer_name=client_nom, phone=phone, email=email,
                callback_url=callback_url, reference=reference,
            )
        except paydunya.PayDunyaError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

        encaisseur = f'{request.user.first_name} {request.user.last_name}'.strip() or request.user.username
        paiement = Paiement.objects.create(
            file_attente=file, montant=montant, mode_paiement=mode, statut='EN_ATTENTE',
            enregistre_par=request.user, encaisseur_nom=encaisseur,
            fournisseur_reference=invoice['token'], telephone_payeur=phone,
        )
        try:
            result = paydunya.start_softpay(
                mode=mode, payment_token=invoice['token'], customer_name=client_nom, phone=phone,
                email=email,
            )
        except paydunya.PayDunyaError as exc:
            paiement.statut = 'ECHEC'
            paiement.message_fournisseur = str(exc)[:500]
            paiement.save(update_fields=['statut', 'message_fournisseur'])
            return Response({'error': str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        paiement.message_fournisseur = str(result.get('message', 'Demande envoyée. Validez sur votre téléphone.'))[:500]
        paiement.save(update_fields=['message_fournisseur'])
        return Response({
            'message': 'Demande envoyée. Le client doit valider le paiement sur son téléphone.',
            'paiement_id': paiement.id, 'statut': paiement.statut,
            'fournisseur_message': paiement.message_fournisseur,
        }, status=status.HTTP_202_ACCEPTED)

    @action(detail=True, methods=['post'], url_path='actualiser-mobile')
    def actualiser_mobile(self, request, pk=None):
        paiement = get_object_or_404(self.get_queryset(), pk=pk)
        if not paiement.fournisseur_reference:
            return Response({'error': 'Ce paiement n’est pas une demande mobile.'}, status=status.HTTP_400_BAD_REQUEST)
        if paiement.statut == 'EN_ATTENTE':
            try:
                data = paydunya.confirm_invoice(paiement.fournisseur_reference)
            except paydunya.PayDunyaError as exc:
                return Response({'error': str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
            provider_data = data.get('data') if isinstance(data.get('data'), dict) else data
            expected_hash = hashlib.sha512(os.getenv('PAYDUNYA_MASTER_KEY', '').encode('utf-8')).hexdigest()
            if not expected_hash or not hmac.compare_digest(str(provider_data.get('hash', '')), expected_hash):
                return Response({'error': 'La réponse du prestataire n’a pas pu être authentifiée.'}, status=status.HTTP_502_BAD_GATEWAY)
            _update_from_provider(paiement, data)
        return Response({'paiement_id': paiement.id, 'statut': paiement.statut, 'message': paiement.message_fournisseur})

    @action(
        detail=False,
        methods=['get'],
        url_path='statistiques-coiffeurs'
    )
    def statistiques_coiffeurs(self, request):
        today = timezone.now().date()
        salons_ids = list(self.get_salons_ids())
        if not salons_ids:
            return Response([])

        coiffeurs = list(
            UserSalon.objects.filter(
                salon_id__in=salons_ids,
            ).filter(
                Q(role__in=['coiffeur', 'employe'])
                | Q(prestations_realisees__isnull=False)
            ).select_related('user', 'salon').distinct().order_by('salon__nom', 'user__first_name', 'user__last_name')
        )
        coiffeur_ids = [membre.id for membre in coiffeurs]
        files_du_salon = (
            Q(salon_id__in=salons_ids)
            | Q(service__salon_id__in=salons_ids)
        )
        paiements_du_salon = (
            Q(file_attente__salon_id__in=salons_ids)
            | Q(file_attente__service__salon_id__in=salons_ids)
        )

        prestations = {
            row['coiffeur_id']: row
            for row in FileAttente.objects.filter(
                files_du_salon,
                coiffeur_id__in=coiffeur_ids,
            ).values('coiffeur_id').annotate(
                nombre_tickets=Count('id'),
                prestations_terminees=Count('id', filter=Q(statut='TERMINE')),
                prestations_en_cours=Count('id', filter=Q(statut='EN_COURS')),
                prestations_en_attente=Count('id', filter=Q(statut='EN_ATTENTE')),
                tickets_aujourd_hui=Count('id', filter=Q(heure_arrivee__date=today)),
                terminees_aujourd_hui=Count('id', filter=Q(statut='TERMINE', heure_fin__date=today)),
            )
        }
        encaissements = {
            row['file_attente__coiffeur_id']: row
            for row in Paiement.objects.filter(
                paiements_du_salon,
                file_attente__coiffeur_id__in=coiffeur_ids,
                statut='VALIDE',
            ).values('file_attente__coiffeur_id').annotate(
                nombre_paiements=Count('id'),
                tickets_avec_paiement=Count('file_attente', distinct=True),
                montant_encaisse=Sum('montant'),
                paiements_aujourd_hui=Count('id', filter=Q(created_at__date=today)),
                montant_aujourd_hui=Sum('montant', filter=Q(created_at__date=today)),
                commission_a_reverser=Sum(ExpressionWrapper(
                    F('montant') * F('file_attente__coiffeur__pourcentage_commission') / Value(100),
                    output_field=DecimalField(max_digits=12, decimal_places=2),
                )),
                commission_aujourd_hui=Sum(ExpressionWrapper(
                    F('montant') * F('file_attente__coiffeur__pourcentage_commission') / Value(100),
                    output_field=DecimalField(max_digits=12, decimal_places=2),
                ), filter=Q(created_at__date=today)),
            )
        }

        versements = {
            row['coiffeur_id']: row['total']
            for row in VersementCoiffeur.objects.filter(
                coiffeur_id__in=coiffeur_ids,
                coiffeur__salon_id__in=salons_ids,
            ).values('coiffeur_id').annotate(total=Sum('montant'))
        }

        rapport = []
        for membre in coiffeurs:
            nom = f"{membre.user.first_name} {membre.user.last_name}".strip() or membre.user.username
            travail = prestations.get(membre.id, {})
            caisse = encaissements.get(membre.id, {})
            commission_generee = caisse.get('commission_a_reverser') or Decimal('0.00')
            commission_versee = versements.get(membre.id, Decimal('0.00'))
            rapport.append({
                'coiffeur_id': membre.id,
                'coiffeur': nom,
                'salon': membre.salon.nom,
                'actif': membre.actif and membre.user.is_active,
                'nombre_tickets': travail.get('nombre_tickets', 0),
                'tickets_aujourd_hui': travail.get('tickets_aujourd_hui', 0),
                'prestations_terminees': travail.get('prestations_terminees', 0),
                'terminees_aujourd_hui': travail.get('terminees_aujourd_hui', 0),
                'prestations_en_cours': travail.get('prestations_en_cours', 0),
                'prestations_en_attente': travail.get('prestations_en_attente', 0),
                'nombre_paiements': caisse.get('nombre_paiements', 0),
                'paiements_aujourd_hui': caisse.get('paiements_aujourd_hui', 0),
                'montant_aujourd_hui': caisse.get('montant_aujourd_hui') or Decimal('0.00'),
                'tickets_avec_paiement': caisse.get('tickets_avec_paiement', 0),
                'montant_encaisse': caisse.get('montant_encaisse') or Decimal('0.00'),
                'pourcentage_commission': membre.pourcentage_commission,
                'commission_generee': commission_generee,
                'commission_versee': commission_versee,
                'commission_a_reverser': max(commission_generee - commission_versee, Decimal('0.00')),
                'commission_aujourd_hui': caisse.get('commission_aujourd_hui') or Decimal('0.00'),
            })

        return Response(rapport)

    @action(detail=False, methods=['post'], url_path='verser-commission')
    def verser_commission(self, request):
        try:
            coiffeur_id = int(request.data.get('coiffeur_id'))
            montant = Decimal(str(request.data.get('montant', '')))
        except (TypeError, ValueError, ArithmeticError):
            return Response({'error': 'Coiffeur ou montant invalide.'}, status=status.HTTP_400_BAD_REQUEST)
        if montant <= 0:
            return Response({'error': 'Le montant doit être supérieur à zéro.'}, status=status.HTTP_400_BAD_REQUEST)

        salons_ids = list(self.get_salons_ids())
        if not UserSalon.objects.filter(
            user=request.user, salon_id__in=salons_ids, role='admin', actif=True
        ).exists():
            return Response({'error': 'Seul l’administrateur peut enregistrer un versement.'}, status=status.HTTP_403_FORBIDDEN)
        coiffeur = get_object_or_404(
            UserSalon.objects.filter(salon_id__in=salons_ids, role__in=['coiffeur', 'employe']),
            pk=coiffeur_id,
        )
        total_paye = Paiement.objects.filter(
            file_attente__coiffeur=coiffeur, statut='VALIDE'
        ).aggregate(total=Sum(ExpressionWrapper(
            F('montant') * F('file_attente__coiffeur__pourcentage_commission') / Value(100),
            output_field=DecimalField(max_digits=12, decimal_places=2),
        )))['total'] or Decimal('0.00')
        deja_verse = VersementCoiffeur.objects.filter(coiffeur=coiffeur).aggregate(total=Sum('montant'))['total'] or Decimal('0.00')
        reste = max(total_paye - deja_verse, Decimal('0.00'))
        if montant > reste:
            return Response({'error': f'Le montant dépasse la commission restante ({reste} FCFA).'}, status=status.HTTP_400_BAD_REQUEST)

        versement = VersementCoiffeur.objects.create(
            coiffeur=coiffeur, montant=montant, enregistre_par=request.user,
            note=str(request.data.get('note', ''))[:200],
        )
        return Response({'id': versement.id, 'montant': versement.montant, 'reste': reste - montant}, status=status.HTTP_201_CREATED)

    # ================= CLIENTS À PAYER =================

    @action(
        detail=False,
        methods=['get'],
        url_path='clients-a-payer'
    )
    def clients_a_payer(self, request):

        files = self.get_files_queryset()

        resultats = []

        for file in files:

            total = file.paiements.filter(statut='VALIDE').aggregate(
                total=Sum('montant')
            )['total'] or Decimal('0.00')

            prix = file.prix_total

            reste = max(
                prix - total,
                Decimal('0.00')
            )

            if reste > 0:

                resultats.append({
                    'file_attente': file.id,

                    'client_nom': (
                        f"{file.client.nom} "
                        f"{file.client.prenom}"
                    ),

                    'service_nom': file.services_noms,

                    'prix_service': prix,

                    'montant_paye': total,

                    'reste': reste,

                    'statut': (
                        'PARTIEL'
                        if total > 0
                        else 'NON_PAYE'
                    ),

                    'date_debut': file.date_debut,
                })

        return Response(resultats)

    # ================= STATISTIQUES =================

    @action(
        detail=False,
        methods=['get'],
        url_path='statistiques'
    )
    def statistiques(self, request):

        now = timezone.now()

        paiements = self.get_queryset().filter(statut='VALIDE')

        paiements_jour = paiements.filter(
            created_at__date=now.date()
        )

        paiements_mois = paiements.filter(
            created_at__year=now.year,
            created_at__month=now.month
        )

        total_jour = paiements_jour.aggregate(
            total=Sum('montant')
        )['total'] or Decimal('0.00')

        total_mois = paiements_mois.aggregate(
            total=Sum('montant')
        )['total'] or Decimal('0.00')

        repartition = paiements_mois.values(
            'mode_paiement'
        ).annotate(
            total=Sum('montant'),
            nombre=Count('id')
        ).order_by('mode_paiement')

        return Response({

            'recettes_jour': total_jour,

            'recettes_mois': total_mois,

            'nombre_paiements': paiements.count(),

            'nombre_paiements_jour': paiements_jour.count(),

            'repartition': list(repartition)

        })

    # ================= PAIEMENTS DU JOUR =================

    @action(
        detail=False,
        methods=['get'],
        url_path='today'
    )
    def today(self, request):

        today = timezone.now().date()

        paiements = self.get_queryset().filter(
            created_at__date=today
        )

        total = paiements.filter(statut='VALIDE').aggregate(
            total=Sum('montant')
        )['total'] or Decimal('0.00')

        serializer = self.get_serializer(
            paiements,
            many=True
        )

        return Response({

            'nombre_paiements': paiements.count(),

            'total_recettes': total,

            'paiements': serializer.data

        })

    # ================= ENREGISTRER UN PAIEMENT =================

    def create(self, request, *args, **kwargs):

        serializer = self.get_serializer(
            data=request.data
        )

        serializer.is_valid(raise_exception=True)

        if serializer.validated_data['mode_paiement'] in ('ORANGE_MONEY', 'MOOV'):
            return Response({
                'error': 'Utilisez le parcours de paiement mobile pour confirmer le paiement auprès du réseau.'
            }, status=status.HTTP_400_BAD_REQUEST)

        file_id = serializer.validated_data[
            'file_attente'
        ].id

        montant = serializer.validated_data['montant']

        with transaction.atomic():

            file = get_object_or_404(
                self.get_files_queryset().select_for_update(),
                pk=file_id
            )

            prix_service = file.prix_total

            deja_paye = file.paiements.filter(statut='VALIDE').aggregate(
                total=Sum('montant')
            )['total'] or Decimal('0.00')

            deja_reserve = file.paiements.filter(statut='EN_ATTENTE').aggregate(
                total=Sum('montant')
            )['total'] or Decimal('0.00')

            reste = prix_service - deja_paye - deja_reserve

            if reste <= 0:

                return Response({

                    'error': 'Ce client a déjà entièrement payé.'

                }, status=status.HTTP_400_BAD_REQUEST)

            if montant <= 0:

                return Response({

                    'error': 'Le montant doit être supérieur à zéro.'

                }, status=status.HTTP_400_BAD_REQUEST)

            if montant > reste:

                return Response({

                    'error': (
                        f"Montant trop élevé. "
                        f"Reste à payer : {reste} FCFA"
                    )

                }, status=status.HTTP_400_BAD_REQUEST)

            paiement = serializer.save(
                file_attente=file,
                statut='VALIDE',
                enregistre_par=request.user,
                encaisseur_nom=(f"{request.user.first_name} {request.user.last_name}".strip() or request.user.username),
            )

            nouveau_total = deja_paye + montant

            nouveau_reste = prix_service - nouveau_total

            statut_paiement = (
                'PAYE'
                if nouveau_reste == 0
                else 'PARTIEL'
            )
            _cloturer_ticket_si_regle(file)

        return Response({

            'message': 'Paiement enregistré avec succès.',

            'file_attente_id': file.id,

            'paiement_id': paiement.id,

            'montant_verse': paiement.montant,

            'montant_paye': nouveau_total,

            'prix_service': prix_service,

            'reste': nouveau_reste,

            'statut': statut_paiement,

            'mode_paiement': paiement.mode_paiement

        }, status=status.HTTP_201_CREATED)
