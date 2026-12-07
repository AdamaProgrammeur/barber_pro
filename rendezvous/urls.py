from rest_framework.routers import DefaultRouter
from .views import RendezvousViewSet

router = DefaultRouter()
router.register('rendez-vous', RendezvousViewSet, basename='rendezvous')
urlpatterns = router.urls
