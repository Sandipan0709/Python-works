"""Analytics API URL Configuration — All AI and analytics endpoints."""
from django.urls import path
from . import api_views

urlpatterns = [
    # ── Standard Analytics ─────────────────────────────────────────────────
    path('<uuid:dataset_id>/', api_views.AnalyticsResultAPIView.as_view(), name='api-analytics'),
    path('<uuid:dataset_id>/charts/<str:chart_name>/', api_views.ChartDataAPIView.as_view(), name='api-chart'),
    path('<uuid:dataset_id>/kpis/', api_views.KPIDataAPIView.as_view(), name='api-kpis'),

    # ── AI Features (Tasks 2-7, 11) ────────────────────────────────────────
    path('ai-query/', api_views.AIQueryView.as_view(), name='api-ai-query'),
    path('nl-query/', api_views.NaturalLanguageQueryView.as_view(), name='api-nl-query'),
    path('ai-status/', api_views.AIStatusView.as_view(), name='api-ai-status'),
    path('<uuid:dataset_id>/report/', api_views.AIReportView.as_view(), name='api-ai-report'),
    path('<uuid:dataset_id>/forecast-explanation/', api_views.ForecastExplanationView.as_view(), name='api-forecast-explain'),
    path('<uuid:dataset_id>/anomalies/', api_views.AnomalyDetectionView.as_view(), name='api-anomalies'),
    path('<uuid:dataset_id>/chart-suggestions/', api_views.ChartSuggestionsView.as_view(), name='api-chart-suggestions'),
    path('<uuid:dataset_id>/recommendations/', api_views.BusinessRecommendationsView.as_view(), name='api-recommendations'),
    path('<uuid:dataset_id>/health-score/', api_views.DatasetHealthScoreView.as_view(), name='api-health-score'),
    path('<uuid:dataset_id>/kpi-detection/', api_views.KPIDetectionView.as_view(), name='api-kpi-detection'),
    path('<uuid:dataset_id>/executive-report/', api_views.ExecutiveReportView.as_view(), name='api-executive-report'),

    # ── Advanced AI Modules ────────────────────────────────────────────────
    path('<uuid:dataset_id>/copilot/', api_views.CopilotQueryView.as_view(), name='api-copilot'),
    path('<uuid:dataset_id>/scenario/', api_views.ScenarioSimulatorView.as_view(), name='api-scenario'),
    path('<uuid:dataset_id>/narrative/', api_views.NarrativeReportView.as_view(), name='api-narrative'),
    path('<uuid:dataset_id>/strategy/', api_views.StrategyAdvisorView.as_view(), name='api-strategy'),
    path('<uuid:dataset_id>/root-cause/', api_views.RootCauseView.as_view(), name='api-root-cause'),
    path('<uuid:dataset_id>/kpis-advanced/', api_views.AdvancedKPIView.as_view(), name='api-kpis-advanced'),
]
