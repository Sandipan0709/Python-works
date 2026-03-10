"""
Insights App - Models
Stores auto-generated business insights derived from dataset analysis.
"""

import uuid
from django.db import models
from datasets.models import Dataset


class Insight(models.Model):
    """A single auto-generated business insight for a dataset."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name='insights')

    # Insight content
    insight_type = models.CharField(max_length=50)   # e.g., 'revenue_trend', 'top_category'
    title = models.CharField(max_length=255)
    body = models.TextField()

    # Display metadata
    value = models.FloatField(null=True, blank=True)  # Key metric value
    trend = models.CharField(max_length=10, blank=True)  # 'up', 'down', 'warning'
    color = models.CharField(max_length=20, default='secondary')
    icon = models.CharField(max_length=50, default='info')

    # Ordering
    priority = models.IntegerField(default=0)  # Higher = more important

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-priority', 'insight_type']
        verbose_name = 'Insight'
        verbose_name_plural = 'Insights'

    def __str__(self):
        return f"{self.dataset.name} - {self.title}"

    @property
    def trend_icon(self):
        icons = {'up': '↑', 'down': '↓', 'warning': '⚠'}
        return icons.get(self.trend, '')

    @property
    def trend_class(self):
        classes = {'up': 'text-success', 'down': 'text-danger', 'warning': 'text-warning'}
        return classes.get(self.trend, '')
