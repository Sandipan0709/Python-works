"""
Autonomous Insight Discovery
-----------------------------
Scans the dataset profile and uses the AI engine to surface non-obvious
patterns: trends, correlations, segment outliers, and seasonal signals.
Results feed directly into the results page insight cards.
"""

import logging
import math
from typing import Dict, List, Optional

from .ai_engine import _ai_client, _build_context, _parse_json

logger = logging.getLogger("analytics")


class InsightDiscovery:
    """
    Runs automatically after dataset upload/analysis to surface key insights.
    Combines statistical pre-screening with AI narrative generation.
    """

    SYSTEM = (
        "You are a senior data analyst. Discover meaningful patterns in datasets. "
        "Focus on actionable, business-relevant insights. Return JSON only."
    )

    def discover(
        self,
        profile: Dict,
        column_roles: Dict,
        dataset_name: str,
        row_count: int,
        existing_ai_report: Optional[Dict] = None,
    ) -> List[Dict]:
        """
        Returns a list of insight dicts:
        [{"type": "trend|correlation|anomaly|segment", "title": "...", "body": "...",
          "impact": "high|medium|low", "icon": "...", "color": "..."}]
        """
        # Reuse existing AI report findings if already computed
        if existing_ai_report and existing_ai_report.get("ai_available"):
            return self._from_ai_report(existing_ai_report)

        stat_insights = self._statistical_prescreen(profile, column_roles)
        ai_insights = self._ai_discover(profile, column_roles, dataset_name, row_count)

        return (ai_insights or stat_insights)[:10]

    # ── Private ─────────────────────────────────────────────────────────────

    def _from_ai_report(self, report: Dict) -> List[Dict]:
        insights = []
        for f in report.get("key_findings", []):
            impact = f.get("impact", "medium")
            color = {"high": "danger", "medium": "warning", "low": "info"}.get(impact, "secondary")
            insights.append({
                "type": "finding",
                "title": f.get("finding", ""),
                "body": f.get("metric", ""),
                "impact": impact,
                "icon": "trending_up",
                "color": color,
            })
        if report.get("anomaly_summary"):
            insights.append({
                "type": "anomaly",
                "title": "Anomaly Alert",
                "body": report["anomaly_summary"],
                "impact": "medium",
                "icon": "warning",
                "color": "warning",
            })
        return insights

    def _statistical_prescreen(self, profile: Dict, column_roles: Dict) -> List[Dict]:
        insights = []
        cols = profile.get("columns", [])
        quality = profile.get("quality", {})

        # Missing data
        miss_pct = quality.get("missing_values_pct", 0)
        if miss_pct > 10:
            insights.append({
                "type": "quality",
                "title": f"High Missing Data: {miss_pct:.1f}%",
                "body": "Significant missing values detected. Consider imputation before analysis.",
                "impact": "high" if miss_pct > 30 else "medium",
                "icon": "warning",
                "color": "danger" if miss_pct > 30 else "warning",
            })

        # High skewness
        for col in cols:
            skew = col.get("skewness") or 0
            if abs(skew) > 2 and col.get("mean") is not None:
                insights.append({
                    "type": "distribution",
                    "title": f"Skewed Distribution: {col['name']}",
                    "body": f"Column has skewness of {skew:.2f}. Log transform may improve model accuracy.",
                    "impact": "medium",
                    "icon": "bar_chart",
                    "color": "info",
                })

        # Strong correlations
        corr = profile.get("correlation_matrix", {})
        seen: set = set()
        for a, row in corr.items():
            for b, v in row.items():
                pair = f"{min(a,b)}:{max(a,b)}"
                if a != b and pair not in seen and isinstance(v, (int, float)):
                    try:
                        fv = float(v)
                        if not math.isnan(fv) and abs(fv) > 0.75:
                            seen.add(pair)
                            direction = "positive" if fv > 0 else "negative"
                            insights.append({
                                "type": "correlation",
                                "title": f"Strong {direction.title()} Correlation",
                                "body": f"{a} and {b} are strongly correlated (r={fv:.2f}). Review for multicollinearity.",
                                "impact": "medium",
                                "icon": "insights",
                                "color": "primary",
                            })
                    except (ValueError, TypeError):
                        pass

        return insights[:8]

    def _ai_discover(
        self,
        profile: Dict,
        column_roles: Dict,
        dataset_name: str,
        row_count: int,
    ) -> Optional[List[Dict]]:
        quality = profile.get("quality", {})
        context = _build_context(profile, column_roles, quality, dataset_name, row_count)

        prompt = f"""{context}

Identify 5-7 specific, actionable insights. Focus on:
- Unusual patterns or outliers
- Strong correlations
- Skewed distributions or data quality issues
- Segment performance differences
- Trend signals

Return JSON array:
[
  {{
    "type": "trend|correlation|anomaly|quality|segment",
    "title": "short title",
    "body": "2 sentence explanation",
    "impact": "high|medium|low",
    "icon": "trending_up|warning|insights|bar_chart|group",
    "color": "primary|success|warning|danger|info"
  }}
]

Return only valid JSON array."""

        raw = _ai_client.complete(self.SYSTEM, prompt, max_tokens=900, json_mode=True)
        if raw:
            parsed = _parse_json(raw)
            if isinstance(parsed, list):
                return parsed
            if isinstance(parsed, dict):
                for key in ("insights", "findings", "results"):
                    if isinstance(parsed.get(key), list):
                        return parsed[key]
        return None
