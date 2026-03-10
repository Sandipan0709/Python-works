"""Analytics Admin — includes AI Request Log monitoring."""
from django.contrib import admin
from django.utils.html import format_html
from .models import AnalyticsResult, AIRequestLog


@admin.register(AnalyticsResult)
class AnalyticsResultAdmin(admin.ModelAdmin):
    list_display = ['dataset', 'status', 'processing_time_s', 'ai_available_badge', 'created_at']
    list_filter = ['status', 'created_at']
    readonly_fields = ['id', 'created_at', 'updated_at']
    search_fields = ['dataset__name']

    def ai_available_badge(self, obj):
        if obj.ai_report.get('ai_available'):
            return format_html('<span style="color:green">✓ AI</span>')
        return format_html('<span style="color:orange">◎ Fallback</span>')
    ai_available_badge.short_description = 'AI Status'


@admin.register(AIRequestLog)
class AIRequestLogAdmin(admin.ModelAdmin):
    list_display = ['created_at', 'model', 'total_tokens_display', 'latency_s', 'success_badge']
    list_filter = ['success', 'model', 'created_at']
    readonly_fields = [f.name for f in AIRequestLog._meta.fields]

    def success_badge(self, obj):
        if obj.success:
            return format_html('<span style="color:green">✓</span>')
        return format_html('<span style="color:red">✗ {}</span>', obj.error_message[:50])
    success_badge.short_description = 'Status'

    def total_tokens_display(self, obj):
        return f"{obj.total_tokens:,}"
    total_tokens_display.short_description = 'Tokens'

    def has_add_permission(self, request):
        return False  # Read-only log
