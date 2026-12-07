
from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.db import transaction
from uuid import uuid4

from .models import UserSalon, Salon


User = get_user_model()


# ==========================================
# SERIALIZER GESTION DES UTILISATEURS
# ==========================================

class UserSalonSerializer(serializers.ModelSerializer):

    username = serializers.CharField(
        source="user.username",
        required=False,
        allow_blank=True,
    )

    first_name = serializers.CharField(
        source="user.first_name",
        required=False,
        allow_blank=True
    )

    last_name = serializers.CharField(
        source="user.last_name",
        required=False,
        allow_blank=True
    )

    email = serializers.EmailField(
        source="user.email",
        required=False,
        allow_blank=True
    )

    telephone = serializers.CharField(
        source="user.telephone",
        required=False,
        allow_blank=True,
    )

    is_active = serializers.BooleanField(
        source="user.is_active",
        required=False,
    )

    password = serializers.CharField(
        write_only=True,
        required=False,
        allow_blank=False,
        style={"input_type": "password"}
    )

    has_usable_password = serializers.SerializerMethodField()

    class Meta:
        model = UserSalon

        fields = [
            "id",
            "user",
            "salon",
            "username",
            "first_name",
            "last_name",
            "email",
            "telephone",
            "password",
            "role",
            "actif",
            "pourcentage_commission",
            "is_active",
            "has_usable_password",
        ]

        read_only_fields = [
            "id",
            "user",
            "salon",
        ]

    def get_has_usable_password(self, obj):
        return obj.user.has_usable_password()

    def validate_username(self, value):
        users = User.objects.filter(username=value)
        if self.instance:
            users = users.exclude(pk=self.instance.user_id)
        if users.exists():
            raise serializers.ValidationError("Ce nom d’utilisateur est déjà utilisé.")
        return value

    def validate(self, attrs):
        role = attrs.get('role', self.instance.role if self.instance else 'employe')
        user_data = attrs.get('user', {})
        username = user_data.get('username', self.instance.user.username if self.instance else '')
        password = attrs.get('password')

        if role != 'coiffeur':
            if not username:
                raise serializers.ValidationError({'username': 'Le nom d’utilisateur est obligatoire pour ce rôle.'})
            if not self.instance and not password:
                raise serializers.ValidationError({'password': 'Le mot de passe est obligatoire pour ce rôle.'})
            if self.instance and not self.instance.user.has_usable_password() and not password:
                raise serializers.ValidationError({'password': 'Définis un mot de passe pour activer la connexion.'})

        return attrs

    @transaction.atomic
    def create(self, validated_data):
        user_data = validated_data.pop("user", {})
        password = validated_data.pop("password", None)

        username = user_data.get('username', '').strip() or f"coiffeur_{uuid4().hex[:12]}"
        user = User(
            username=username,
            email=user_data.get("email", ""),
            first_name=user_data.get("first_name", ""),
            last_name=user_data.get("last_name", ""),
            telephone=user_data.get("telephone", ""),
            is_active=user_data.get("is_active", True),
        )
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save()

        return UserSalon.objects.create(
            user=user,
            **validated_data
        )

    @transaction.atomic
    def update(self, instance, validated_data):
        user_data = validated_data.pop("user", {})
        password = validated_data.pop("password", None)
        new_role = validated_data.get('role', instance.role)

        # Modification des informations Django
        user = instance.user

        for field, value in user_data.items():
            setattr(user, field, value)

        if password:
            user.set_password(password)
        elif new_role == 'coiffeur' and instance.role != 'coiffeur':
            other_active_memberships = UserSalon.objects.filter(
                user=user, actif=True
            ).exclude(pk=instance.pk).exists()
            if not other_active_memberships:
                user.set_unusable_password()

        user.save()

        # Modification des informations UserSalon
        for field, value in validated_data.items():
            setattr(instance, field, value)

        instance.save()

        return instance


# ==========================================
# SERIALIZER PROFIL DU SALON
# ==========================================

class SalonSerializer(serializers.ModelSerializer):

    class Meta:
        model = Salon
        fields = "__all__"
        read_only_fields = ('id', 'numero_salon', 'date_creation', 'status', 'paiement_effectue')
