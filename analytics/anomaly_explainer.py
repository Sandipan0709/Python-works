"""
Anomaly Explainer & Root Cause Analysis
----------------------------------------
When anomalies are detected, this module investigates contributing columns,
recent trends, and correlations to generate a business-level explanation.
"""

import logging
import math
from typing import Dict, List, Optional

from .ai_engine import _ai_client, _build_context, _parse_json

logger = logging.getLogger("analytics")


class AnomalyExplainerAdvanced:
    """
    Deep root cause analysis for detected anomalies.
    Goes beyond the base AnomalyExplainer with richer correlation context.
    """

    SYSTEM = (
        "You are a root cause analysis expert. Investigate data anomalies and "
        "generate clear business explanations. Return JSON only."
    )

    def explain_anomaly(
        self,
        anomaly: Dict,
        profile: Dict,
        column_roles: Dict,
        dataset_name: str,
        df=None,
    ) -> Dict:
        """
        Deep-dive explanation for a single anomaly.

        Args:
            anomaly:    Anomaly dict from AnomalyExplainer/AnomalyService
            profile:    Dataset column profile
            column_roles: Role map
            dataset_name: Display name
            df:         Optional DataFrame for live statistical analysis

        Returns:
            Dict with root_cause, contributing_factors, business_impact, remediation_steps
        """
        stat_context = self._build_stat_context(anomaly, profile, df)
        ai_result = self._ai_explain(anomaly, profile, column_roles, dataset_name, stat_context)
        if ai_result:
            ai_result["anomaly"] = anomaly
            ai_result["ai_available"] = True
            return ai_result

        return self._fallback_explain(anomaly, stat_context)

    def batch_explain(
        self,
        anomalies: List[Dict],
        profile: Dict,
        column_roles: Dict,
        dataset_name: str,
    ) -> Dict:
        """
        Explain a collection of anomalies together (single AI call).
        More efficient than per-anomaly calls.
        """
        if not anomalies:
            return {"anomalies": [], "overall_severity": "none", "summary": "No anomalies detected."}

        quality = profile.get("quality", {})
        context = _build_context(
            profile, column_roles, quality, dataset_name,
            quality.get("total_rows", 0)
        )

        anomaly_text = "\n".join(
            f"  [{i+1}] [{a.get('type', 'unknown')}] {a.get('column', '?')}: "
            f"{a.get('description', '')} (severity={a.get('severity', 'unknown')})"
            for i, a in enumerate(anomalies[:8])
        )

        prompt = f"""{context[:500]}

Detected anomalies:
{anomaly_text}

Return JSON:
{{
  "overall_severity": "critical|high|medium|low",
  "summary": "2-sentence overview",
  "root_cause_hypotheses": ["cause 1", "cause 2", "cause 3"],
  "business_impact": "2 sentences on business implications",
  "priority_anomalies": [1, 2],
  "remediation_steps": [
    {{"step": "action", "urgency": "immediate|investigate|monitor"}}
  ],
  "data_quality_score_impact": -5
}}"""

        raw = _ai_client.complete(self.SYSTEM, prompt, max_tokens=700, json_mode=True)
        if raw:
            result = _parse_json(raw) or {}
            result["anomalies"] = anomalies
            result["ai_available"] = True
            return result

        return {
            "anomalies": anomalies,
            "overall_severity": self._compute_severity(anomalies),
            "summary": f"{len(anomalies)} anomalies detected across the dataset.",
            "root_cause_hypotheses": ["Data entry errors", "System integration issues"],
            "business_impact": "Anomalies may affect downstream reports and model accuracy.",
            "remediation_steps": [{"step": "Investigate high-severity anomalies first", "urgency": "immediate"}],
            "ai_available": False,
        }

    # ── Private ─────────────────────────────────────────────────────────────

    def _build_stat_context(self, anomaly: Dict, profile: Dict, df) -> str:
        col = anomaly.get("column", "")
        col_meta = next((c for c in profile.get("columns", []) if c.get("name") == col), {})

        lines = [f"Anomalous column: {col}"]
        if col_meta.get("mean") is not None:
            lines.append(
                f"Stats: mean={col_meta['mean']:.2f} std={col_meta.get('std', 0):.2f} "
                f"min={col_meta.get('min_val', 0):.2f} max={col_meta.get('max_val', 0):.2f}"
            )

        # Find correlated columns
        corr = profile.get("correlation_matrix", {}).get(col, {})
        related = [
            (k, float(v)) for k, v in corr.items()
            if k != col and isinstance(v, (int, float)) and not math.isnan(float(v)) and abs(float(v)) > 0.5
        ]
        if related:
            related.sort(key=lambda x: -abs(x[1]))
            lines.append("Related columns: " + ", ".join(f"{k}(r={v:.2f})" for k, v in related[:3]))

        return "\n".join(lines)

    def _ai_explain(
        self, anomaly: Dict, profile: Dict, column_roles: Dict,
        dataset_name: str, stat_context: str
    ) -> Optional[Dict]:
        prompt = f"""Dataset: {dataset_name}
{stat_context}

Anomaly: [{anomaly.get('type')}] in column '{anomaly.get('column')}'
Description: {anomaly.get('description', '')}
Severity: {anomaly.get('severity', 'unknown')}
Value: {anomaly.get('value', 'N/A')} | Z-score: {anomaly.get('z_score', 'N/A')}

Return JSON:
{{
  "root_cause": "most likely explanation",
  "contributing_factors": ["factor 1", "factor 2"],
  "business_impact": "impact on business operations or reporting",
  "remediation_steps": ["step 1", "step 2"],
  "investigation_queries": ["what to check first", "what to check second"],
  "false_positive_likelihood": "high|medium|low",
  "urgency": "immediate|investigate|monitor"
}}"""

        raw = _ai_client.complete(self.SYSTEM, prompt, max_tokens=500, json_mode=True)
        if raw:
            return _parse_json(raw)
        return None

    def _fallback_explain(self, anomaly: Dict, stat_context: str) -> Dict:
        atype = anomaly.get("type", "unknown")
        explanations = {
            "extreme_high": "Unexpectedly high value may indicate a data entry error, special promotion, or one-time event.",
            "extreme_low": "Unusually low value could reflect missing data, system outage, or a seasonal trough.",
            "high_skewness": "Extreme skewness often indicates a power-law distribution or outliers pulling the mean.",
            "excessive_nulls": "High null rate may indicate a data pipeline failure or optional field with low adoption.",
        }
        return {
            "anomaly": anomaly,
            "root_cause": explanations.get(atype, "Unusual value detected. Manual investigation recommended."),
            "contributing_factors": ["Data quality issue", "Possible system or process change"],
            "business_impact": "May affect reporting accuracy and downstream models.",
            "remediation_steps": ["Review source data", "Check for pipeline errors"],
            "investigation_queries": ["Check raw data source", "Compare with prior period"],
            "false_positive_likelihood": "medium",
            "urgency": "investigate",
            "ai_available": False,
        }

    def _compute_severity(self, anomalies: List[Dict]) -> str:
        levels = [a.get("severity", "low") for a in anomalies]
        if "critical" in levels:
            return "critical"
        if "high" in levels:
            return "high"
        return "medium" if "medium" in levels else "low"
