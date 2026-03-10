"""Datasets App - URL Configuration"""
from django.urls import path
from . import views
app_name = 'datasets'
urlpatterns = [
    path('', views.DatasetListView.as_view(), name='list'),
    path('upload/', views.DatasetUploadView.as_view(), name='upload'),
    path('<uuid:pk>/', views.DatasetDetailView.as_view(), name='detail'),
    path('<uuid:pk>/delete/', views.DatasetDeleteView.as_view(), name='delete'),
    path('<uuid:pk>/download/', views.DatasetDownloadView.as_view(), name='download'),
    path('<uuid:pk>/mappings/', views.UpdateColumnMappingView.as_view(), name='update_mappings'),
]
