from django.urls import path
from . import views
app_name = 'analytics'
urlpatterns = [
    path('<uuid:dataset_id>/run/',             views.RunAnalyticsView.as_view(),     name='run'),
    path('<uuid:dataset_id>/results/',         views.AnalyticsResultsView.as_view(), name='results'),
    path('<uuid:dataset_id>/explore/',         views.DataExplorerView.as_view(),     name='explore'),
    path('<uuid:dataset_id>/ask/',             views.NLQueryView.as_view(),          name='ask'),
    path('<uuid:dataset_id>/autonomous/',      views.AutonomousAnalysisView.as_view(), name='autonomous'),
    path('<uuid:dataset_id>/forecast/',        views.ForecastView.as_view(),         name='forecast'),
    path('<uuid:dataset_id>/ai-report/',       views.AIReportView.as_view(),         name='ai_report'),
    path('<uuid:dataset_id>/charts/<str:chart_name>/', views.ChartDataAPIView.as_view(), name='chart_data'),
]
