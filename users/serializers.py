"""Users App - REST API Serializers"""

from rest_framework import serializers
from .models import User, UserActivity


class UserSerializer(serializers.ModelSerializer):
    """User profile serializer."""
    full_name = serializers.ReadOnlyField()
    datasets_count = serializers.ReadOnlyField()
    storage_used_mb = serializers.ReadOnlyField()
    can_upload_dataset = serializers.ReadOnlyField()
    plan_limits = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'username', 'email', 'first_name', 'last_name',
            'full_name', 'company', 'job_title', 'plan', 'avatar',
            'datasets_count', 'storage_used_mb', 'can_upload_dataset',
            'plan_limits', 'onboarding_completed', 'created_at',
        ]
        read_only_fields = ['id', 'email', 'plan', 'created_at']

    def get_plan_limits(self, obj):
        return obj.get_plan_limits()


class UserActivitySerializer(serializers.ModelSerializer):
    class Meta:
        model = UserActivity
        fields = ['id', 'activity_type', 'description', 'created_at']
