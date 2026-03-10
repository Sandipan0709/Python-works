"""Dashboard App - URL Configuration"""
from django.urls import path
from . import views
app_name = 'dashboard'
urlpatterns = [
    path('', views.DashboardOverviewView.as_view(), name='overview'),
    path('api-docs/', views.DashboardAPIView.as_view(), name='api_docs'),
]
