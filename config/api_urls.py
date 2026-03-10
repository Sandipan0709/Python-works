"""
SaaS Analytics Dashboard - REST API URL Configuration
Versioned API endpoints following REST conventions.
"""

from django.urls import path, include

app_name = 'api'

urlpatterns = [
    # Authentication API
    path('auth/', include('users.api_urls')),

    # Dataset API
    path('datasets/', include('datasets.api_urls')),

    # Analytics API
    path('analytics/', include('analytics.api_urls')),

    # Insights API
    path('insights/', include('insights.api_urls')),

    # Dashboard API
    path('dashboard/', include('dashboard.api_urls')),
]
