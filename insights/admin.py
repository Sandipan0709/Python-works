"""Insights App - Admin"""
from django.contrib import admin
from .models import Insight


@admin.register(Insight)
class InsightAdmin(admin.ModelAdmin):
    list_display  = ['title', 'dataset', 'insight_type', 'color', 'priority', 'created_at']
    list_filter   = ['insight_type', 'color', 'created_at']
    search_fields = ['title', 'body', 'dataset__name']
    readonly_fields = ['id', 'created_at']
    ordering = ['-created_at']
