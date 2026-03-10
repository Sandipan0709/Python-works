from django.urls import path
from . import views
app_name = 'insights'
urlpatterns = [
    path('<uuid:dataset_id>/', views.InsightListView.as_view(), name='list'),
]
