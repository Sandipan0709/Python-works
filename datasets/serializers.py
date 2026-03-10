"""Datasets App - Serializers"""
from rest_framework import serializers
from .models import Dataset

class DatasetSerializer(serializers.ModelSerializer):
    file_size_mb = serializers.ReadOnlyField()
    is_ready = serializers.ReadOnlyField()
    columns = serializers.SerializerMethodField()
    owner_email = serializers.ReadOnlyField(source='owner.email')

    class Meta:
        model = Dataset
        fields = ['id', 'name', 'description', 'file_type', 'file_size_mb',
                  'status', 'row_count', 'column_count', 'data_quality_score',
                  'is_ready', 'columns', 'owner_email', 'created_at']
        read_only_fields = ['id', 'status', 'row_count', 'column_count', 'created_at']

    def get_columns(self, obj):
        return obj.get_column_names()
