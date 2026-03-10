"""Datasets App - Admin"""
from django.contrib import admin
from .models import Dataset, DatasetColumnMapping

@admin.register(Dataset)
class DatasetAdmin(admin.ModelAdmin):
    list_display = ['name', 'owner', 'file_type', 'status', 'row_count', 'data_quality_score', 'created_at']
    list_filter = ['status', 'file_type', 'created_at']
    search_fields = ['name', 'owner__email']
    readonly_fields = ['id', 'created_at', 'updated_at', 'processed_at']

@admin.register(DatasetColumnMapping)
class ColumnMappingAdmin(admin.ModelAdmin):
    list_display = ['dataset', 'column_name', 'role', 'is_confirmed']
    list_filter = ['role', 'is_confirmed']
