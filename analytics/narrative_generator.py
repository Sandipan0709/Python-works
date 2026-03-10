"""
Narrative Report Generator
---------------------------
Generates a polished executive-level report narrative from analytics results.
Combines statistical data, AI findings, anomalies, and KPIs into a
structured document suitable for presenting to stakeholders.
"""

import logging
from typing import Dict, List, Optional

from .ai_engine import _ai_client, _build_context, _parse_json

logger = logging.getLogger("analytics")


class NarrativeGenerator:
    """
    Builds a full executive report from analytics and AI components.
    Supports plain text and structured section output.
    """

    SYSTEM = (
        "You are a business intelligence analyst writing a formal executive report. "
        "Be professional, data-driven, and concise. Return JSON only."
    )

    def generate_executive_report(
        self,
        profile: Dict,
        column_roles: Dict,
        dataset_name: str,
        row_count: int,
        ai_report: Optional[Dict] = None,
        health_score: Optional[Dict] = None,
        kpis: Optional[List[Dict]] = None,
        anomalies: Optional[Dict] = None,
    ) -> Dict:
        """
        Produce a structured executive report.

        Returns dict with:
            title, date, executive_summary, sections (list), appendix, ai_available
        """
        # Reuse AI report fields if already available
        if ai_report and ai_report.get("ai_available"):
            return self._build_from_existing(ai_report, health_score, kpis, anomalies, dataset_name)

        context = _build_context(
            profile, column_roles, profile.get("quality", {}), dataset_name, row_count
        )
        kpi_text = self._format_kpis(kpis or [])
        health_text = self._format_health(health_score or {})
        anomaly_text = self._format_anomalies(anomalies or {})

        prompt = f"""{context}

{kpi_text}
{health_text}
{anomaly_text}

Write a professional executive report with the following structure.

Return JSON:
{{
  "title": "Executive Analytics Report: {dataset_name}",
  "executive_summary": "3-4 sentence high-level summary",
  "sections": [
    {{
      "heading": "Key Performance Indicators",
      "body": "2-3 sentences about KPIs",
      "bullets": ["point 1", "point 2"]
    }},
    {{
      "heading": "Key Findings",
      "body": "2-3 sentences about main findings",
      "bullets": ["finding 1", "finding 2", "finding 3"]
    }},
    {{
      "heading": "Data Quality Assessment",
      "body": "1-2 sentences on data quality",
      "bullets": []
    }},
    {{
      "heading": "Risks & Anomalies",
      "body": "1-2 sentences on risks",
      "bullets": ["risk 1", "risk 2"]
    }},
    {{
      "heading": "Strategic Recommendations",
      "body": "1-2 sentences on recommendations",
      "bullets": ["recommendation 1", "recommendation 2", "recommendation 3"]
    }}
  ],
  "conclusion": "2 sentence closing statement"
}}"""

        raw = _ai_client.complete(self.SYSTEM, prompt, max_tokens=1200, json_mode=True)
        if raw:
            result = _parse_json(raw)
            if result:
                result["ai_available"] = True
                result["dataset_name"] = dataset_name
                result["row_count"] = row_count
                return result

        return self._fallback_report(profile, dataset_name, row_count, ai_report, health_score)

    # ── Private ─────────────────────────────────────────────────────────────

    def _build_from_existing(
        self,
        ai_report: Dict,
        health_score: Optional[Dict],
        kpis: Optional[List[Dict]],
        anomalies: Optional[Dict],
        dataset_name: str,
    ) -> Dict:
        sections = [
            {
                "heading": "Executive Summary",
                "body": ai_report.get("executive_summary", ""),
                "bullets": [],
            },
            {
                "heading": "Key Findings",
                "body": ai_report.get("data_narrative", ""),
                "bullets": [f.get("finding", "") for f in ai_report.get("key_findings", [])[:5]],
            },
            {
                "heading": "Risks",
                "body": "",
                "bullets": ai_report.get("risk_factors", []),
            },
            {
                "heading": "Strategic Recommendations",
                "body": "",
                "bullets": [r.get("action", "") for r in ai_report.get("recommendations", [])[:5]],
            },
        ]

        if anomalies and anomalies.get("anomalies"):
            sections.append({
                "heading": "Anomalies & Data Quality",
                "body": anomalies.get("summary", ""),
                "bullets": anomalies.get("root_cause_hypotheses", [])[:3],
            })

        return {
            "title": f"Executive Analytics Report: {dataset_name}",
            "executive_summary": ai_report.get("executive_summary", ""),
            "sections": sections,
            "conclusion": "Review recommendations and prioritize by business impact.",
            "ai_available": True,
            "dataset_name": dataset_name,
        }

    def _fallback_report(
        self,
        profile: Dict,
        dataset_name: str,
        row_count: int,
        ai_report: Optional[Dict],
        health_score: Optional[Dict],
    ) -> Dict:
        quality = profile.get("quality", {})
        score = health_score.get("score", quality.get("quality_score", 0)) if health_score else quality.get("quality_score", 0)
        col_count = len(profile.get("columns", []))

        summary = (
            f"Dataset '{dataset_name}' contains {row_count:,} rows and {col_count} columns. "
            f"Data quality score: {score}/100. "
            "Configure GROQ_API_KEY for full AI-powered narrative generation."
        )

        return {
            "title": f"Executive Analytics Report: {dataset_name}",
            "executive_summary": summary,
            "sections": [
                {
                    "heading": "Dataset Overview",
                    "body": f"{row_count:,} rows × {col_count} columns.",
                    "bullets": [],
                },
                {
                    "heading": "Data Quality",
                    "body": f"Quality score: {score}/100. Missing values: {quality.get('missing_values_pct', 0):.1f}%.",
                    "bullets": [],
                },
                {
                    "heading": "Recommendations",
                    "body": "Review data quality and configure AI for deeper insights.",
                    "bullets": ["Address missing values", "Review duplicate rows", "Enable AI analysis"],
                },
            ],
            "conclusion": "Enable GROQ_API_KEY for full executive-level AI narrative.",
            "ai_available": False,
            "dataset_name": dataset_name,
            "row_count": row_count,
        }

    @staticmethod
    def _format_kpis(kpis: List[Dict]) -> str:
        if not kpis:
            return ""
        lines = ["Key KPIs:"]
        for k in kpis[:5]:
            lines.append(f"  {k.get('name', k.get('column'))}: {k.get('formatted_value', k.get('value', 'N/A'))}")
        return "\n".join(lines)

    @staticmethod
    def _format_health(health: Dict) -> str:
        if not health:
            return ""
        return (
            f"Data health: score={health.get('score', 'N/A')}/100 "
            f"grade={health.get('grade', '?')} "
            f"issues=[{', '.join(health.get('issues', [])[:3])}]"
        )

    @staticmethod
    def _format_anomalies(anomalies: Dict) -> str:
        if not anomalies or not anomalies.get("anomalies"):
            return ""
        count = len(anomalies["anomalies"])
        severity = anomalies.get("overall_severity", "unknown")
        return f"Anomalies: {count} detected (severity={severity}). {anomalies.get('summary', '')}"
