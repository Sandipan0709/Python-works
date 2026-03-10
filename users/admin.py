"""Users App - Admin Configuration"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import User, UserActivity


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = [
        'email', 'full_name', 'company', 'plan',
        'datasets_count', 'is_active', 'created_at'
    ]
    list_filter = ['plan', 'is_active', 'is_staff', 'created_at']
    search_fields = ['email', 'first_name', 'last_name', 'company']
    ordering = ['-created_at']

    fieldsets = BaseUserAdmin.fieldsets + (
        ('Profile', {'fields': ('company', 'job_title', 'bio', 'phone', 'avatar')}),
        ('SaaS', {'fields': ('plan', 'datasets_quota', 'total_storage_mb')}),
        ('Status', {'fields': ('email_verified', 'onboarding_completed', 'last_active')}),
    )

    readonly_fields = ['created_at', 'updated_at', 'last_active', 'api_calls_today']


@admin.register(UserActivity)
class UserActivityAdmin(admin.ModelAdmin):
    list_display = ['user', 'activity_type', 'description', 'ip_address', 'created_at']
    list_filter = ['activity_type', 'created_at']
    search_fields = ['user__email', 'description']
    ordering = ['-created_at']
    readonly_fields = ['created_at']
