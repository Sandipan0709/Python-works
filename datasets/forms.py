"""
Datasets App - Forms
File upload validation and column mapping forms.
"""

import os
from django import forms
from django.conf import settings
from .models import Dataset


class DatasetUploadForm(forms.ModelForm):
    """
    Dataset upload form with file type and size validation.
    """

    class Meta:
        model = Dataset
        fields = ['name', 'description', 'file']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g., Q4 2024 Sales Data',
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Optional: describe what this dataset contains...',
            }),
            'file': forms.FileInput(attrs={
                'class': 'form-control',
                'accept': '.csv,.xlsx,.xls',
            }),
        }

    def clean_file(self):
        file = self.cleaned_data.get('file')
        if not file:
            raise forms.ValidationError('No file was uploaded.')

        # Validate extension
        ext = os.path.splitext(file.name)[1].lower()
        allowed = getattr(settings, 'ALLOWED_UPLOAD_EXTENSIONS', ['.csv', '.xlsx', '.xls'])
        if ext not in allowed:
            raise forms.ValidationError(
                f'Unsupported file type: {ext}. '
                f'Allowed types: {", ".join(allowed)}'
            )

        # Validate file size
        max_mb = getattr(settings, 'MAX_UPLOAD_SIZE_MB', 50)
        max_bytes = max_mb * 1024 * 1024
        if file.size > max_bytes:
            raise forms.ValidationError(
                f'File too large: {file.size / (1024*1024):.1f}MB. '
                f'Maximum allowed: {max_mb}MB.'
            )

        return file

    def clean_name(self):
        name = self.cleaned_data.get('name', '').strip()
        if len(name) < 3:
            raise forms.ValidationError('Dataset name must be at least 3 characters.')
        return name


class ColumnMappingForm(forms.Form):
    """Dynamic form for assigning roles to columns."""
    pass  # Built dynamically in the view based on dataset columns
