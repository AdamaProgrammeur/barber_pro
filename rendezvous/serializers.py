from rest_framework import serializers
from .models import Rendezvous


class RendezvousSerializer(serializers.ModelSerializer):
    client_nom = serializers.SerializerMethodField()
    service_nom = serializers.CharField(source='service.nom', read_only=True)

    class Meta:
        model = Rendezvous
        fields = ('id', 'client', 'client_nom', 'service', 'service_nom', 'date_heure', 'statut', 'notes')

    def get_client_nom(self, obj):
        return f'{obj.client.prenom} {obj.client.nom}'

    def validate(self, attrs):
        request = self.context['request']
        salon_id = request.user.usersalon_set.filter(actif=True).values_list('salon_id', flat=True).first()
        client = attrs.get('client', getattr(self.instance, 'client', None))
        service = attrs.get('service', getattr(self.instance, 'service', None))
        if client and client.salon_id != salon_id:
            raise serializers.ValidationError({'client': 'Ce client ne fait pas partie de votre salon.'})
        if service and service.salon_id != salon_id:
            raise serializers.ValidationError({'service': 'Ce service ne fait pas partie de votre salon.'})
        return attrs
