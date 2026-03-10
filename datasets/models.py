"""
Datasets App - Models
Handles file upload, storage, and metadata tracking for uploaded datasets.
"""

import os
import uuid
from django.db import models
from django.utils.translation import gettext_lazy as _
from users.models import User


def dataset_upload_path(instance, filename):
    """Generate a secure upload path: media/datasets/<user_id>/<uuid>/<filename>"""
    ext = os.path.splitext(filename)[1].lower()
    safe_filename = f"{uuid.uuid4().hex}{ext}"
    return f"datasets/{instance.owner.id}/{safe_filename}"


class Dataset(models.Model):
    """
    Core model representing an uploaded dataset.
    Tracks file metadata, processing status, and column information.
    """

    class Status(models.TextChoices):
        PENDING   = 'pending',    _('Pending')
        PROCESSING = 'processing', _('Processing')
        READY     = 'ready',      _('Ready')
        FAILED    = 'failed',     _('Failed')

    class FileType(models.TextChoices):
        CSV   = 'csv',  _('CSV')
        EXCEL = 'xlsx', _('Excel')
        XLS   = 'xls',  _('Excel (Legacy)')

    # Identity
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='datasets')
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)

    # File information
    file = models.FileField(upload_to=dataset_upload_path)
    original_filename = models.CharField(max_length=255)
    file_type = models.CharField(max_length=10, choices=FileType.choices)
    file_size = models.BigIntegerField(default=0)   # Bytes
    encoding = models.CharField(max_length=20, default='utf-8')

    # Processing status
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    error_message = models.TextField(blank=True)

    # Dataset statistics (populated after processing)
    row_count = models.IntegerField(default=0)
    column_count = models.IntegerField(default=0)
    columns_metadata = models.JSONField(default=dict)  # Column names, types, stats
    sample_data = models.JSONField(default=list)        # First 5 rows for preview

    # Data quality metrics
    missing_values_count = models.IntegerField(default=0)
    duplicate_rows_count = models.IntegerField(default=0)
    data_quality_score = models.FloatField(default=0.0)  # 0-100

    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = _('Dataset')
        verbose_name_plural = _('Datasets')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['owner', 'status']),
            models.Index(fields=['created_at']),
        ]

    def __str__(self):
        return f"{self.name} ({self.owner.email})"

    @property
    def file_size_mb(self):
        """File size in megabytes."""
        return round(self.file_size / (1024 * 1024), 2)

    @property
    def is_ready(self):
        return self.status == self.Status.READY

    @property
    def has_analytics(self):
        """Check if analytics have been run on this dataset."""
        return self.analytics_results.exists()

    def get_column_names(self):
        """Return list of column names."""
        return [col['name'] for col in self.columns_metadata.get('columns', [])]

    def get_numeric_columns(self):
        """Return list of numeric column names."""
        return [
            col['name'] for col in self.columns_metadata.get('columns', [])
            if col.get('dtype') in ['int64', 'float64', 'int32', 'float32']
        ]

    def get_categorical_columns(self):
        """Return list of categorical column names."""
        return [
            col['name'] for col in self.columns_metadata.get('columns', [])
            if col.get('dtype') in ['object', 'category', 'bool']
        ]


class DatasetTag(models.Model):
    """Tags for organizing datasets."""
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name='tags')
    name = models.CharField(max_length=50)

    class Meta:
        unique_together = ['dataset', 'name']

    def __str__(self):
        return self.name


class DatasetColumnMapping(models.Model):
    """
    Stores user-defined column role mappings.
    Allows users to mark which columns represent dates, revenue, category, etc.
    This enables the analytics engine to generate more accurate insights.
    """

    class ColumnRole(models.TextChoices):
        DATE       = 'date',       _('Date/Time')
        REVENUE    = 'revenue',    _('Revenue/Amount')
        CATEGORY   = 'category',   _('Category')
        PRODUCT    = 'product',    _('Product')
        CUSTOMER   = 'customer',   _('Customer')
        QUANTITY   = 'quantity',   _('Quantity')
        REGION     = 'region',     _('Region/Location')
        IDENTIFIER = 'identifier', _('Identifier/ID')
        OTHER      = 'other',      _('Other')

    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name='column_mappings')
    column_name = models.CharField(max_length=255)
    role = models.CharField(max_length=20, choices=ColumnRole.choices, default=ColumnRole.OTHER)
    display_name = models.CharField(max_length=255, blank=True)
    is_confirmed = models.BooleanField(default=False)  # User confirmed this mapping

    class Meta:
        unique_together = ['dataset', 'column_name']

    def __str__(self):
        return f"{self.dataset.name} - {self.column_name}: {self.role}"
