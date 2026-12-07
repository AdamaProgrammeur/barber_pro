from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    UserViewSet,
    MyTokenObtainPairView,
    ProfileAPIView,
    RegisterSalonAPIView,
    demo_login_view,
)

app_name = 'accounts'

# Router utilisateurs
router = DefaultRouter()

router.register(
    'users',
    UserViewSet,
    basename='users'
)

# API REST
api_urlpatterns = [
    path(
        'token/',
        MyTokenObtainPairView.as_view(),
        name='token_obtain_pair'
    ),

    path(
        'token/refresh/',
        TokenRefreshView.as_view(),
        name='token_refresh'
    ),

    path(
        'demo-login/',
        demo_login_view,
        name='demo_login'
    ),

    path(
        'profile/',
        ProfileAPIView.as_view(),
        name='profile'
    ),

    path(
        'register-salon/',
        RegisterSalonAPIView.as_view(),
        name='register_salon'
    ),

    path('', include(router.urls)),
]

urlpatterns = [

    # Namespace API imbriqué
    path(
        'api/',
        include(
            (api_urlpatterns, 'api'),
            namespace='api'
        )
    ),
]