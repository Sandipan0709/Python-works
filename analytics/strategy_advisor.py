"""
AI Strategy Advisor
--------------------
Generates prioritized business strategy recommendations based on dataset
analysis, detected KPIs, anomalies, and trends.
Goes deeper than the basic RecommendationEngine with structured action plans.
"""

import logging
from typing import Dict, List, Optional

from .ai_engine import _ai_client, _build_context, _parse_json

logger = logging.getLogger("analytics")

STRATEGY_CATEGORIES = [
    "Revenue Growth",
    "Cost Optimization",
    "Customer Retention",
    "Operational Efficiency",
    "Risk Mitigation",
    "Data Quality",
    "Market Expansion",
    "Product Development",
]


class StrategyAdvisor:
    """
    Generates strategic business recommendations from dataset insights.
    """

    SYSTEM = (
        "You are a senior business strategy consultant. "
        "Produce specific, data-backed strategic recommendations. "
        "Prioritize actions by expected impact and feasibility. Return JSON only."
    )

    def advise(
        self,
        profile: Dict,
        column_roles: Dict,
        dataset_name: str,
        row_count: int,
        ai_report: Optional[Dict] = None,
        anomalies: Optional[Dict] = None,
        kpis: Optional[List[Dict]] = None,
    ) -> Dict:
        """
        Generate a strategic action plan.

        Returns:
            Dict with strategic_vision, recommendations (list), quick_wins,
                  long_term_plays, risk_mitigations, ai_available
        """
        # Reuse recommendations from existing AI report if present
        if ai_report and ai_report.get("recommendations") and ai_report.get("ai_available"):
            return self._enrich_existing(ai_report, anomalies, kpis)

        quality = profile.get("quality", {})
        context = _build_context(profile, column_roles, quality, dataset_name, row_count)
        enrichments = self._build_enrichment_context(ai_report, anomalies, kpis)

        prompt = f"""{context}

{enrichments}

Based on this data, generate a comprehensive strategic action plan.

Return JSON:
{{
  "strategic_vision": "one sentence overall strategic direction",
  "recommendations": [
    {{
      "category": "one of: {', '.join(STRATEGY_CATEGORIES)}",
      "action": "specific action to take",
      "rationale": "why this matters based on the data",
      "expected_impact": "quantified or described expected outcome",
      "priority": "immediate|short_term|long_term",
      "effort": "low|medium|high",
      "kpi_affected": "column or metric this action impacts"
    }}
  ],
  "quick_wins": ["action 1", "action 2"],
  "long_term_plays": ["strategy 1", "strategy 2"],
  "risk_mitigations": ["mitigation 1", "mitigation 2"],
  "success_metrics": ["metric 1", "metric 2"]
}}

Include 5-7 recommendations covering different categories."""

        raw = _ai_client.complete(self.SYSTEM, prompt, max_tokens=1000, json_mode=True)
        if raw:
            result = _parse_json(raw)
            if result and result.get("recommendations"):
                result["ai_available"] = True
                result["dataset_name"] = dataset_name
                return result

        return self._fallback_advice(profile, column_roles, dataset_name)

    def get_focused_advice(
        self,
        focus_area: str,
        profile: Dict,
        column_roles: Dict,
        dataset_name: str,
        ai_report: Optional[Dict] = None,
    ) -> Dict:
        """
        Get targeted recommendations for a specific business area.
        Example: focus_area = "revenue growth" or "customer churn"
        """
        quality = profile.get("quality", {})
        context = _build_context(profile, column_roles, quality, dataset_name, 0)

        existing_insights = ""
        if ai_report and ai_report.get("key_findings"):
            findings = [f.get("finding", "") for f in ai_report["key_findings"][:3]]
            existing_insights = "Known findings: " + "; ".join(findings)

        prompt = f"""{context}

Focus area: {focus_area}
{existing_insights}

Provide 3-5 targeted recommendations specifically for improving '{focus_area}'.

Return JSON:
{{
  "focus": "{focus_area}",
  "recommendations": [
    {{
      "action": "specific action",
      "detail": "how to execute this",
      "expected_outcome": "what to expect",
      "timeline": "1 week|1 month|1 quarter",
      "data_signal": "which column/metric signals this opportunity"
    }}
  ],
  "key_insight": "one sentence summarizing the main opportunity in this area"
}}"""

        raw = _ai_client.complete(self.SYSTEM, prompt, max_tokens=600, json_mode=True)
        if raw:
            result = _parse_json(raw)
            if result:
                result["ai_available"] = True
                return result

        return {
            "focus": focus_area,
            "recommendations": [
                {
                    "action": f"Analyze {focus_area} trends in depth",
                    "detail": "Run detailed analysis on relevant columns",
                    "expected_outcome": "Better understanding of drivers",
                    "timeline": "1 week",
                    "data_signal": "Various numeric columns",
                }
            ],
            "key_insight": f"Configure GROQ_API_KEY for AI-powered {focus_area} recommendations.",
            "ai_available": False,
        }

    # ── Private ─────────────────────────────────────────────────────────────

    def _enrich_existing(
        self,
        ai_report: Dict,
        anomalies: Optional[Dict],
        kpis: Optional[List[Dict]],
    ) -> Dict:
        recs = ai_report.get("recommendations", [])
        quick_wins = [r["action"] for r in recs if r.get("priority") == "immediate"][:3]
        long_term = [r["action"] for r in recs if r.get("priority") == "long_term"][:2]

        risk_mitigations = list(ai_report.get("risk_factors", []))[:3]
        if anomalies and anomalies.get("anomalies"):
            for a in (anomalies.get("recommendations") or [])[:2]:
                risk_mitigations.append(a.get("action", ""))

        kpi_names = [k.get("name", "") for k in (kpis or [])][:3]
        success_metrics = kpi_names or ["Revenue", "Customer Count", "Data Quality Score"]

        return {
            "strategic_vision": ai_report.get("executive_summary", ""),
            "recommendations": recs,
            "quick_wins": quick_wins or ["Review data quality", "Set up monitoring dashboards"],
            "long_term_plays": long_term or ["Build predictive models", "Expand data collection"],
            "risk_mitigations": risk_mitigations or ["Monitor for data anomalies"],
            "success_metrics": success_metrics,
            "ai_available": True,
            "source": "existing_ai_report",
        }

    def _fallback_advice(self, profile: Dict, column_roles: Dict, dataset_name: str) -> Dict:
        quality = profile.get("quality", {})
        miss = quality.get("missing_values_pct", 0)
        recs = []

        if miss > 5:
            recs.append({
                "category": "Data Quality",
                "action": f"Address {miss:.1f}% missing values",
                "rationale": "Missing data reduces analysis reliability",
                "expected_impact": "Higher model accuracy and reporting confidence",
                "priority": "immediate",
                "effort": "medium",
                "kpi_affected": "data_quality_score",
            })

        recs.append({
            "category": "Operational Efficiency",
            "action": "Automate regular data pipeline checks",
            "rationale": "Catch data quality issues early",
            "expected_impact": "Reduced time spent on data cleaning",
            "priority": "short_term",
            "effort": "medium",
            "kpi_affected": "processing_time",
        })

        return {
            "strategic_vision": f"Improve data quality and leverage {dataset_name} for data-driven decisions.",
            "recommendations": recs,
            "quick_wins": ["Fix missing data", "Review data collection process"],
            "long_term_plays": ["Build predictive models", "Establish KPI tracking dashboard"],
            "risk_mitigations": ["Monitor data quality scores", "Set alerts for anomalies"],
            "success_metrics": ["Data quality score", "Missing value rate"],
            "ai_available": False,
        }

    @staticmethod
    def _build_enrichment_context(
        ai_report: Optional[Dict],
        anomalies: Optional[Dict],
        kpis: Optional[List[Dict]],
    ) -> str:
        lines = []
        if ai_report and ai_report.get("key_findings"):
            findings = [f.get("finding", "") for f in ai_report["key_findings"][:3]]
            lines.append("Key findings: " + "; ".join(findings))
        if anomalies and anomalies.get("overall_severity"):
            lines.append(f"Anomaly severity: {anomalies['overall_severity']}. {anomalies.get('summary', '')}")
        if kpis:
            kpi_summary = ", ".join(
                f"{k.get('name', '')}={k.get('formatted_value', '')}"
                for k in kpis[:4]
            )
            lines.append(f"KPIs: {kpi_summary}")
        return "\n".join(lines)
