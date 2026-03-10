"""
Dashboard App - Views
Main dashboard with KPI summary, recent datasets, and activity feed.
"""

from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import TemplateView
from django.db.models import Count, Sum, Avg, F
from django.utils import timezone
from datetime import timedelta

from datasets.models import Dataset
from analytics.models import AnalyticsResult
from insights.models import Insight
from users.models import UserActivity


class DashboardOverviewView(LoginRequiredMixin, TemplateView):
    """
    Main dashboard landing page.
    Aggregates key metrics from all user datasets.
    """
    template_name = 'dashboard/overview.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        now = timezone.now()
        thirty_days_ago = now - timedelta(days=30)

        # ── Dataset Stats ──────────────────────────────────────────────────────
        all_datasets = Dataset.objects.filter(owner=user)
        context['total_datasets']   = all_datasets.count()
        context['ready_datasets']   = all_datasets.filter(status=Dataset.Status.READY).count()
        context['pending_datasets'] = all_datasets.filter(status=Dataset.Status.PENDING).count()
        context['failed_datasets']  = all_datasets.filter(status=Dataset.Status.FAILED).count()

        # ── Recent Datasets ────────────────────────────────────────────────────
        context['recent_datasets'] = all_datasets.order_by('-created_at')[:5]

        # ── Insights Count ─────────────────────────────────────────────────────
        context['total_insights'] = Insight.objects.filter(
            dataset__owner=user
        ).count()

        # ── Recent Insights ────────────────────────────────────────────────────
        context['recent_insights'] = Insight.objects.filter(
            dataset__owner=user
        ).order_by('-created_at')[:6]

        # ── Activity Feed ──────────────────────────────────────────────────────
        context['recent_activities'] = UserActivity.objects.filter(
            user=user
        ).order_by('-created_at')[:8]

        # ── Upload Activity (30d) ──────────────────────────────────────────────
        context['datasets_last_30d'] = all_datasets.filter(
            created_at__gte=thirty_days_ago
        ).count()

        # ── Avg Data Quality ──────────────────────────────────────────────────
        quality_avg = all_datasets.filter(
            status=Dataset.Status.READY
        ).aggregate(avg=Avg('data_quality_score'))
        context['avg_quality_score'] = round(quality_avg['avg'] or 0, 1)

        # ── Storage Used ──────────────────────────────────────────────────────
        context['storage_used_mb'] = round(user.storage_used_mb, 1)
        context['storage_quota_mb'] = user.get_plan_limits()['storage_mb']

        # ── Plan info ─────────────────────────────────────────────────────────
        context['plan_limits'] = user.get_plan_limits()

        # ── Onboarding checklist ──────────────────────────────────────────────
        context['onboarding'] = {
            'registered': True,
            'uploaded_dataset': all_datasets.exists(),
            'ran_analytics': AnalyticsResult.objects.filter(
                dataset__owner=user, status=AnalyticsResult.Status.COMPLETED
            ).exists(),
            'completed': user.onboarding_completed,
        }

        return context


class DashboardAPIView(LoginRequiredMixin, TemplateView):
    """API documentation page."""
    template_name = 'dashboard/api_docs.html'
