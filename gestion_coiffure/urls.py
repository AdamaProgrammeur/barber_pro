from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),

    # Interface HTML
    path('', include('frontend.urls')),

    # API REST
    path('api/', include('dashbord.urls')),
    path('api/', include('file_attente.urls')),
    path('api/', include('clients.urls')),
    path('api/', include('depenses.urls')),
    path('api/', include('paiements.urls')),
    path('api/', include('services.urls')),
    path('api/', include('rendezvous.urls')),

    # API Salon
    path('', include('salon.urls')),

    # Comptes et authentification
    path('accounts/', include('accounts.urls', namespace='accounts')),

    # Profil utilisateur
    path('', include('user_profile.urls')),
]

if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )
