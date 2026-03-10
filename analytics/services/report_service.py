"""
Report Service
==============
Generates comprehensive executive reports combining analytics + AI insights.
"""

import logging
from typing import Dict

logger = logging.getLogger("analytics")


class ReportService:
    """
    Assembles full executive reports from analytics results.
    Combines: AI report, anomalies, KPIs, health score, recommendations.
    """

    def build_executive_report(self, analytics_result) -> Dict:
        """
        Build a complete executive-level report for a dataset.
        
        Returns a unified report dict containing all AI analysis components,
        suitable for displaying on the dashboard or exporting as PDF.
        """
        from analytics.services.ai_service import AIAnalyticsService
        from analytics.services.anomaly_service import AnomalyService
        from analytics.services.kpi_service import KPIService

        ai_svc = AIAnalyticsService()
        anom_svc = AnomalyService()
        kpi_svc = KPIService()

        dataset = analytics_result.dataset

        # Gather all components (each is individually cached)
        ai_report = ai_svc.get_or_generate_report(analytics_result)
        health_score = ai_svc.get_health_score(analytics_result)
        kpis = kpi_svc.get_kpis_with_values(analytics_result)
        anomalies = anom_svc.analyze(analytics_result)
        recommendations = ai_svc.get_recommendations(analytics_result)

        return {
            "dataset": {
                "id": str(dataset.id),
                "name": dataset.name,
                "row_count": dataset.row_count,
                "column_count": dataset.column_count,
                "created_at": dataset.created_at.isoformat(),
            },
            "ai_report": ai_report,
            "health_score": health_score,
            "kpis": kpis,
            "anomalies": anomalies,
            "recommendations": recommendations,
            "processing_time_s": analytics_result.processing_time_s,
            "ai_available": ai_report.get("ai_available", False),
        }
