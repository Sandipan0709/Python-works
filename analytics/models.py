"""
Analytics App - Models
Stores computed analytics results for each dataset,
plus AI request logging for observability.
"""

import uuid
from django.db import models
from datasets.models import Dataset


class AnalyticsResult(models.Model):
    """
    Stores the complete analytics output for a dataset run.
    Results are cached here to avoid re-processing on every page load.
    """

    class Status(models.TextChoices):
        PENDING    = 'pending',    'Pending'
        RUNNING    = 'running',    'Running'
        COMPLETED  = 'completed',  'Completed'
        FAILED     = 'failed',     'Failed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name='analytics_results')

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)

    # Raw analysis outputs (stored as JSON blobs)
    profile_data      = models.JSONField(default=dict)    # Column profiles & quality
    cleaning_report   = models.JSONField(default=dict)    # Steps applied
    column_roles      = models.JSONField(default=dict)    # Auto-detected roles
    chart_data        = models.JSONField(default=dict)    # Chart-ready data
    summary_stats     = models.JSONField(default=dict)    # describe() output
    ai_report         = models.JSONField(default=dict)    # AI-generated insights & report

    # Execution metadata
    processing_time_s = models.FloatField(default=0.0)
    error_message     = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Analytics Result'
        verbose_name_plural = 'Analytics Results'

    def __str__(self):
        return f"Analytics for {self.dataset.name} [{self.status}]"

    @property
    def is_completed(self):
        return self.status == self.Status.COMPLETED

    def get_chart(self, chart_name: str) -> dict:
        """Return specific chart data by name."""
        return self.chart_data.get(chart_name, {})

    def get_kpis(self) -> dict:
        """Extract key KPI values from profile and chart data."""
        kpis = {}
        profile = self.profile_data

        # Revenue total from insights or chart data
        revenue_trend = self.chart_data.get('revenue_trend', {})
        if revenue_trend and revenue_trend.get('datasets'):
            data = revenue_trend['datasets'][0].get('data', [])
            if data:
                kpis['total_revenue'] = sum(data)
                kpis['avg_monthly_revenue'] = sum(data) / len(data) if data else 0

        quality = profile.get('quality', {})
        kpis['data_quality_score'] = quality.get('quality_score', 0)
        kpis['total_rows'] = quality.get('total_rows', 0)

        return kpis


class AIRequestLog(models.Model):
    """
    Audit log for every OpenAI API call made by the platform.
    Used for cost tracking, performance monitoring, and debugging.
    """

    id             = models.BigAutoField(primary_key=True)
    model          = models.CharField(max_length=50, default="gpt-4o")
    prompt_tokens  = models.IntegerField(default=0)
    completion_tokens = models.IntegerField(default=0)
    latency_s      = models.FloatField(default=0.0)   # API round-trip time
    success        = models.BooleanField(default=True)
    error_message  = models.TextField(blank=True)
    created_at     = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "AI Request Log"
        verbose_name_plural = "AI Request Logs"
        indexes = [
            models.Index(fields=["created_at"]),
            models.Index(fields=["success"]),
        ]

    def __str__(self):
        status = "✓" if self.success else "✗"
        return f"[{status}] {self.model} | {self.prompt_tokens + self.completion_tokens} tokens | {self.latency_s:.2f}s"

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    @classmethod
    def usage_summary(cls) -> dict:
        """Return aggregate usage stats for admin monitoring."""
        from django.db.models import Sum, Avg, Count
        stats = cls.objects.aggregate(
            total_calls=Count("id"),
            successful_calls=Count("id", filter=models.Q(success=True)),
            total_tokens=Sum("prompt_tokens") + Sum("completion_tokens"),
            avg_latency=Avg("latency_s"),
        )
        stats["total_tokens"] = stats.get("total_tokens") or 0
        stats["success_rate"] = (
            (stats["successful_calls"] / stats["total_calls"] * 100)
            if stats["total_calls"] else 0
        )
        return stats


class AIReportCache(models.Model):
    """Cache AI analysis results by dataset hash to avoid redundant API calls."""

    hash_key     = models.CharField(max_length=16, unique=True, db_index=True)
    dataset_name = models.CharField(max_length=255, blank=True)
    report       = models.JSONField(default=dict)
    created_at   = models.DateTimeField(auto_now_add=True)
    updated_at   = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        verbose_name = "AI Report Cache"

    def __str__(self):
        return f"{self.dataset_name} [{self.hash_key}]"
