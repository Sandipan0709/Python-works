"""
KPI Service
===========
Automated KPI detection and value extraction from analytics results.
"""

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger("analytics")


class KPIService:
    """
    Detect, extract, and enrich KPI data from analytics results.
    """

    def get_kpis_with_values(self, analytics_result) -> List[Dict]:
        """
        Auto-detect KPIs and enrich them with computed values.
        """
        from analytics.ai_engine import detect_kpis

        kpis = detect_kpis(
            profile=analytics_result.profile_data,
            column_roles=analytics_result.column_roles,
        )

        # Enrich with chart data where available
        chart_data = analytics_result.chart_data
        for kpi in kpis:
            col = kpi.get("column")
            # Try to get aggregated value from chart data
            if col:
                kpi["chart_available"] = any(
                    col.lower() in str(key).lower()
                    for key in chart_data.keys()
                )

        return kpis

    def compute_summary_kpis(self, analytics_result) -> Dict:
        """
        Compute high-level summary KPIs for the dashboard header.
        Returns: total_rows, quality_score, numeric_columns, completeness, etc.
        """
        profile = analytics_result.profile_data
        quality = profile.get("quality", {})
        cols = profile.get("columns", [])
        dataset = analytics_result.dataset

        numeric_cols = [c for c in cols if c.get("mean") is not None]
        cat_cols = [c for c in cols if c.get("top_values")]
        date_cols = [c for c in cols if c.get("min_date")]
        miss_pct = quality.get("missing_values_pct", 0)

        return {
            "total_rows": dataset.row_count,
            "total_columns": dataset.column_count,
            "numeric_columns": len(numeric_cols),
            "categorical_columns": len(cat_cols),
            "date_columns": len(date_cols),
            "quality_score": quality.get("quality_score", 0),
            "completeness_pct": round(100 - miss_pct, 1),
            "missing_pct": round(miss_pct, 1),
            "duplicate_rows": quality.get("duplicate_rows", 0),
            "processing_time_s": analytics_result.processing_time_s,
            "ai_available": bool(analytics_result.ai_report.get("ai_available")),
        }
