from rest_framework import serializers


class PlanRouteRequestSerializer(serializers.Serializer):
    origin = serializers.CharField(max_length=200, trim_whitespace=True)
    destination = serializers.CharField(max_length=200, trim_whitespace=True)
    departure_time = serializers.DateTimeField()
    load_weight = serializers.FloatField(min_value=0, max_value=200000)
