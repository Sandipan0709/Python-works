"""Analytics App - Serializers"""
from rest_framework import serializers
from .models import AnalyticsResult

class AnalyticsResultSerializer(serializers.ModelSerializer):
    kpis = serializers.SerializerMethodField()
    class Meta:
        model = AnalyticsResult
        fields = ['id', 'dataset', 'status', 'chart_data', 'column_roles',
                  'processing_time_s', 'kpis', 'created_at']
    def get_kpis(self, obj):
        return obj.get_kpis()
