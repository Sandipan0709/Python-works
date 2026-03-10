"""
Datasets App - Views
Handles file upload, validation, listing, and management.
"""

import os
import logging
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages
from django.shortcuts import redirect, get_object_or_404
from django.views.generic import ListView, DetailView, CreateView, DeleteView, View
from django.urls import reverse_lazy, reverse
from django.conf import settings
from django.http import HttpResponse, FileResponse, JsonResponse

from .models import Dataset, DatasetColumnMapping
from .forms import DatasetUploadForm, ColumnMappingForm

logger = logging.getLogger('analytics')


class DatasetListView(LoginRequiredMixin, ListView):
    """List all datasets for the current user."""
    model = Dataset
    template_name = 'datasets/list.html'
    context_object_name = 'datasets'
    paginate_by = 12

    def get_queryset(self):
        qs = Dataset.objects.filter(owner=self.request.user).order_by('-created_at')
        # Search filtering
        q = self.request.GET.get('q', '')
        if q:
            qs = qs.filter(name__icontains=q)
        status_filter = self.request.GET.get('status', '')
        if status_filter:
            qs = qs.filter(status=status_filter)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context['total_datasets'] = Dataset.objects.filter(owner=user).count()
        context['ready_datasets'] = Dataset.objects.filter(owner=user, status=Dataset.Status.READY).count()
        context['search_query'] = self.request.GET.get('q', '')
        context['status_filter'] = self.request.GET.get('status', '')
        context['can_upload'] = user.can_upload_dataset
        return context


class DatasetUploadView(LoginRequiredMixin, CreateView):
    """Handle dataset file upload with validation."""
    model = Dataset
    form_class = DatasetUploadForm
    template_name = 'datasets/upload.html'

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not request.user.can_upload_dataset:
            messages.error(
                request,
                f'You have reached your dataset limit ({request.user.datasets_quota}). '
                f'Please upgrade your plan to upload more.'
            )
            return redirect('datasets:list')
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        # Attach owner before saving
        dataset = form.save(commit=False)
        dataset.owner = self.request.user
        dataset.original_filename = form.cleaned_data['file'].name
        dataset.file_size = form.cleaned_data['file'].size

        # Determine file type from extension
        ext = os.path.splitext(dataset.original_filename)[1].lower().lstrip('.')
        dataset.file_type = ext if ext in ['csv', 'xlsx', 'xls'] else 'csv'

        dataset.save()

        messages.success(
            request=self.request,
            message=(
                f'Dataset "{dataset.name}" uploaded successfully! '
                f'Click "Run Analytics" to generate insights.'
            )
        )
        return redirect('datasets:detail', pk=dataset.pk)

    def form_invalid(self, form):
        messages.error(self.request, 'Upload failed. Please check the form errors below.')
        return super().form_invalid(form)


class DatasetDetailView(LoginRequiredMixin, DetailView):
    """Show dataset details, column mapping, and analytics status."""
    model = Dataset
    template_name = 'datasets/detail.html'
    context_object_name = 'dataset'

    def get_queryset(self):
        return Dataset.objects.filter(owner=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        dataset = self.object

        # Column mappings
        context['column_mappings'] = DatasetColumnMapping.objects.filter(dataset=dataset)

        # Latest analytics result
        from analytics.models import AnalyticsResult
        context['latest_result'] = AnalyticsResult.objects.filter(
            dataset=dataset
        ).order_by('-created_at').first()

        # Insights count
        from insights.models import Insight
        context['insights_count'] = Insight.objects.filter(dataset=dataset).count()

        return context


class DatasetDeleteView(LoginRequiredMixin, DeleteView):
    """Delete a dataset and its associated file."""
    model = Dataset
    template_name = 'datasets/confirm_delete.html'
    success_url = reverse_lazy('datasets:list')

    def get_queryset(self):
        return Dataset.objects.filter(owner=self.request.user)

    def form_valid(self, form):
        dataset = self.object
        # Delete physical file
        if dataset.file and os.path.exists(dataset.file.path):
            os.remove(dataset.file.path)
        messages.success(self.request, f'Dataset "{dataset.name}" deleted successfully.')
        return super().form_valid(form)


class DatasetDownloadView(LoginRequiredMixin, View):
    """Download original dataset file."""

    def get(self, request, pk):
        dataset = get_object_or_404(Dataset, pk=pk, owner=request.user)
        if not dataset.file or not os.path.exists(dataset.file.path):
            messages.error(request, 'File not found.')
            return redirect('datasets:detail', pk=pk)

        response = FileResponse(
            open(dataset.file.path, 'rb'),
            as_attachment=True,
            filename=dataset.original_filename
        )
        return response


class UpdateColumnMappingView(LoginRequiredMixin, View):
    """AJAX endpoint to update column role mappings."""

    def post(self, request, pk):
        dataset = get_object_or_404(Dataset, pk=pk, owner=request.user)
        import json
        try:
            data = json.loads(request.body)
            mappings = data.get('mappings', {})

            # Clear existing auto-detected mappings
            DatasetColumnMapping.objects.filter(dataset=dataset, is_confirmed=False).delete()

            for column_name, role in mappings.items():
                DatasetColumnMapping.objects.update_or_create(
                    dataset=dataset,
                    column_name=column_name,
                    defaults={'role': role, 'is_confirmed': True}
                )

            return JsonResponse({'status': 'success', 'message': 'Column mappings updated.'})
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
