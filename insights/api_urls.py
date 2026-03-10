from django.urls import path
from rest_framework import generics, permissions, serializers
from .models import Insight
from datasets.models import Dataset
from django.shortcuts import get_object_or_404

class InsightSerializer(serializers.ModelSerializer):
    class Meta:
        model = Insight
        fields = ['id', 'insight_type', 'title', 'body', 'value', 'trend', 'color', 'icon', 'created_at']

class InsightListAPIView(generics.ListAPIView):
    serializer_class = InsightSerializer
    permission_classes = [permissions.IsAuthenticated]
    def get_queryset(self):
        dataset = get_object_or_404(Dataset, id=self.kwargs['dataset_id'], owner=self.request.user)
        return Insight.objects.filter(dataset=dataset)

urlpatterns = [
    path('<uuid:dataset_id>/', InsightListAPIView.as_view(), name='api-insights'),
]
