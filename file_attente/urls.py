from django.urls import path, include
from rest_framework.routers import DefaultRouter

from .views import FileAttenteViewSet, imprimer_ticket


router = DefaultRouter()

router.register(
    r'file-attente',
    FileAttenteViewSet,
    basename='file-attente'
)

urlpatterns = [
    path(
        'file-attente/<int:pk>/imprimer/',
        imprimer_ticket,
        name='imprimer-ticket'
    ),

    path('', include(router.urls)),
]