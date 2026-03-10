"""Datasets API URL Configuration"""
from django.urls import path
from . import api_views
urlpatterns = [
    path('', api_views.DatasetListCreateAPIView.as_view(), name='api-datasets'),
    path('<uuid:pk>/', api_views.DatasetDetailAPIView.as_view(), name='api-dataset-detail'),
]
