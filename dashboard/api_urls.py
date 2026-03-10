"""Dashboard API URLs"""
from django.urls import path
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import permissions
from datasets.models import Dataset
from insights.models import Insight
from analytics.models import AnalyticsResult

class DashboardSummaryAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    def get(self, request):
        user = request.user
        return Response({
            'total_datasets': Dataset.objects.filter(owner=user).count(),
            'ready_datasets': Dataset.objects.filter(owner=user, status='ready').count(),
            'total_insights': Insight.objects.filter(dataset__owner=user).count(),
            'avg_quality': Dataset.objects.filter(owner=user, status='ready').values_list('data_quality_score', flat=True),
            'storage_used_mb': round(user.storage_used_mb, 2),
            'plan': user.plan,
        })

urlpatterns = [
    path('summary/', DashboardSummaryAPIView.as_view(), name='api-summary'),
]
