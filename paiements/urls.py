from django.urls import path, include
from rest_framework.routers import DefaultRouter

from .views import PaiementViewSet, paydunya_callback

router = DefaultRouter()

router.register(
    r'paiements',
    PaiementViewSet,
    basename='paiements'
)

urlpatterns = [
    path('paiements/paydunya/callback/', paydunya_callback, name='paydunya-callback'),
    path('', include(router.urls)),
]
