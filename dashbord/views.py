from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from datetime import timedelta
from decimal import Decimal
from django.db.models import Sum, Q, Count, ExpressionWrapper, DecimalField, Value
from django.utils import timezone
from file_attente.models import FileAttente
from paiements.models import Paiement
from depenses.models import Depense
from salon.models import UserSalon, VersementCoiffeur
from salon.permissions import is_salon_active
from django.db.models import F


class IsAdminDashboard(permissions.BasePermission):
    def has_permission(self, request, view):
        if not is_salon_active(request.user):
            return False
        return UserSalon.objects.filter(user=request.user, role='admin').exists()


class DashboardView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminDashboard]

    def get(self, request):
        # Le projet peut fonctionner avec USE_TZ=False : localdate() échoue
        # alors car timezone.now() renvoie une datetime sans fuseau.
        today = timezone.now().date()

        user_salon = UserSalon.objects.filter(user=request.user, role='admin').first()
        if not user_salon:
            return Response({"error": "Salon introuvable"}, status=status.HTTP_404_NOT_FOUND)
        salon = user_salon.salon

        # ── File d'attente ──────────────────────────────────────
        file_qs = FileAttente.objects.filter(
            Q(service__salon=salon) | Q(salon=salon)
        ).distinct()

        clients_stats = {
            "total":      file_qs.count(),
            "en_attente": file_qs.filter(statut='EN_ATTENTE').count(),
            "en_cours":   file_qs.filter(statut='EN_COURS').count(),
            "termine":    file_qs.filter(statut='TERMINE').count(),
        }

        # ── Paiements ────────────────────────────────────────────
        paiement_qs = Paiement.objects.filter(
            Q(file_attente__service__salon=salon) | Q(file_attente__salon=salon)
        ).distinct()

        p_today = paiement_qs.filter(created_at__date=today, statut='VALIDE')
        p_all   = paiement_qs.filter(statut='VALIDE')
        commission_expression = ExpressionWrapper(
            F('montant') * F('file_attente__coiffeur__pourcentage_commission') / Value(100),
            output_field=DecimalField(max_digits=12, decimal_places=2),
        )

        paiements_stats = {
            "count_today":        p_today.count(),
            "total_amount_today": p_today.aggregate(t=Sum('montant'))['t'] or 0,
            "total_amount_all":   p_all.aggregate(t=Sum('montant'))['t'] or 0,
            "commission_today": p_today.aggregate(t=Sum(commission_expression))['t'] or Decimal('0.00'),
        }

        # ── Activité quotidienne par coiffeur ───────────────────
        coiffeurs = list(
            UserSalon.objects.filter(
                salon=salon,
                role__in=['coiffeur', 'employe'],
            ).select_related('user').order_by('user__first_name', 'user__last_name', 'user__username')
        )
        coiffeur_ids = [membre.id for membre in coiffeurs]
        tickets_du_jour = {
            row['coiffeur_id']: row
            for row in FileAttente.objects.filter(
                Q(service__salon=salon) | Q(salon=salon),
                coiffeur_id__in=coiffeur_ids,
            ).values('coiffeur_id').annotate(
                tickets_du_jour=Count('id', filter=Q(heure_arrivee__date=today)),
                en_attente=Count('id', filter=Q(statut='EN_ATTENTE')),
                en_cours=Count('id', filter=Q(statut='EN_COURS')),
                termines=Count('id', filter=Q(statut='TERMINE', heure_fin__date=today)),
            )
        }
        paiements_par_coiffeur = {
            row['file_attente__coiffeur_id']: row
            for row in p_today.filter(
                file_attente__coiffeur_id__in=coiffeur_ids,
            ).values('file_attente__coiffeur_id').annotate(
                nombre_paiements=Count('id'),
                montant_encaisse=Sum('montant'),
                commission_aujourd_hui=Sum(commission_expression),
            )
        }
        commissions_totales = {
            row['file_attente__coiffeur_id']: row['total'] or Decimal('0.00')
            for row in p_all.filter(
                file_attente__coiffeur_id__in=coiffeur_ids,
            ).values('file_attente__coiffeur_id').annotate(total=Sum(commission_expression))
        }
        commissions_versees = {
            row['coiffeur_id']: row['total'] or Decimal('0.00')
            for row in VersementCoiffeur.objects.filter(
                coiffeur_id__in=coiffeur_ids, coiffeur__salon=salon
            ).values('coiffeur_id').annotate(total=Sum('montant'))
        }
        activite_coiffeurs = []
        for membre in coiffeurs:
            user = membre.user
            travail = tickets_du_jour.get(membre.id, {})
            caisse = paiements_par_coiffeur.get(membre.id, {})
            nom = f'{user.first_name} {user.last_name}'.strip() or user.username
            activite_coiffeurs.append({
                'coiffeur_id': membre.id,
                'coiffeur': nom,
                'tickets_du_jour': travail.get('tickets_du_jour', 0),
                'en_attente': travail.get('en_attente', 0),
                'en_cours': travail.get('en_cours', 0),
                'termines': travail.get('termines', 0),
                'nombre_paiements': caisse.get('nombre_paiements', 0),
                'montant_encaisse': float(caisse.get('montant_encaisse') or Decimal('0.00')),
                'pourcentage_commission': float(membre.pourcentage_commission),
                'commission_aujourd_hui': float(caisse.get('commission_aujourd_hui') or Decimal('0.00')),
                'commission_a_verser': float(max(
                    commissions_totales.get(membre.id, Decimal('0.00'))
                    - commissions_versees.get(membre.id, Decimal('0.00')),
                    Decimal('0.00'),
                )),
            })

        # ── Historique paiements 7 derniers jours ────────────────
        historique_paiements = []
        for i in range(6, -1, -1):
            jour = today - timedelta(days=i)
            total = paiement_qs.filter(
                created_at__date=jour, statut='VALIDE'
            ).aggregate(t=Sum('montant'))['t'] or 0
            historique_paiements.append({
                "date":  jour.strftime('%d/%m'),
                "total": float(total),
            })

        # ── Historique file (toutes les files du salon) ──────────
        historique_file = []
        for f in file_qs.select_related('client', 'service').prefetch_related('paiements').order_by('-heure_arrivee')[:50]:
            montant_paye = f.paiements.filter(statut='VALIDE').aggregate(t=Sum('montant'))['t'] or 0
            prix         = f.prix_total if f.service else 0
            reste        = float(prix) - float(montant_paye)
            historique_file.append({
                "client":       f"{f.client.nom} {f.client.prenom}" if f.client else "-",
                "service":      f.services_noms if f.service else "-",
                "prix":         float(prix),
                "montant_paye": float(montant_paye),
                "reste":        reste,
                "statut":       f.statut,
                "date":         f.heure_arrivee.strftime('%d/%m/%Y %H:%M') if f.heure_arrivee else "-",
            })

        # ── Dépenses ─────────────────────────────────────────────
        depense_qs = Depense.objects.filter(salon=salon)
        depenses_stats = {
            "total_today": float(depense_qs.filter(date=today).aggregate(t=Sum('montant'))['t'] or 0),
            "total_all":   float(depense_qs.aggregate(t=Sum('montant'))['t'] or 0),
            "count_today": depense_qs.filter(date=today).count(),
        }
        # 5 dernières dépenses
        dernieres_depenses = list(
            depense_qs.values('libelle', 'montant', 'categorie', 'date')[:5]
        )
        for d in dernieres_depenses:
            d['montant'] = float(d['montant'])
            d['date']    = d['date'].strftime('%d/%m/%Y')

        # ── Produits & stock ─────────────────────────────────────
        produits_stats = {"total": 0, "stock_bas": 0, "valeur_stock": 0, "alertes": []}
        try:
            from produits.models import Produit
            produits_actifs = Produit.objects.filter(salon=salon, actif=True)
            bas = produits_actifs.filter(stock__lte=F('stock_min')).order_by('stock')
            produits_stats = {
                "total":        produits_actifs.count(),
                "stock_bas":    bas.count(),
                "valeur_stock": float(sum(p.prix_achat * p.stock for p in produits_actifs)),
                "alertes":      [{"nom": p.nom, "stock": p.stock, "stock_min": p.stock_min} for p in bas[:5]],
            }
        except Exception:
            pass  # l'app produits n'est pas encore installée

        # ── Utilisateurs ─────────────────────────────────────────
        membres = UserSalon.objects.filter(salon=salon)
        users_stats = {
            "administrateurs": membres.filter(role='admin').count(),
            "receptionnistes": membres.filter(role='receptionniste').count(),
        }

        me = membres.filter(user=request.user).first()
        user_connecte = {
            "username": request.user.username,
            "email":    request.user.email,
            "role":     me.role if me else None,
        }

        return Response({
            "clients":              clients_stats,
            "paiements":            paiements_stats,
            "activite_coiffeurs":   activite_coiffeurs,
            "historique_paiements": historique_paiements,
            "historique_file":      historique_file,
            "depenses":             depenses_stats,
            "dernieres_depenses":   dernieres_depenses,
            "produits":             produits_stats,
            "users":                users_stats,
            "user_connecte":        user_connecte,
        }, status=status.HTTP_200_OK)
