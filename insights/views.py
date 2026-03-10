"""Insights App - Views"""
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import ListView
from django.shortcuts import get_object_or_404
from datasets.models import Dataset
from .models import Insight

class InsightListView(LoginRequiredMixin, ListView):
    model = Insight
    template_name = 'insights/list.html'
    context_object_name = 'insights'

    def get_queryset(self):
        self.dataset = get_object_or_404(Dataset, id=self.kwargs['dataset_id'], owner=self.request.user)
        return Insight.objects.filter(dataset=self.dataset)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['dataset'] = self.dataset
        return context
