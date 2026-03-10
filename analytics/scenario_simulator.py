"""
Scenario Simulation Engine
---------------------------
Simple statistical "what-if" engine.
Uses linear regression on numeric columns to project outcome changes
when input variables are adjusted by the user.
"""

import logging
from typing import Dict, List, Optional

from .ai_engine import _ai_client, _parse_json

logger = logging.getLogger("analytics")


class ScenarioSimulator:
    """
    Simulates projected outcomes when a numeric variable is changed.
    Example: "What if marketing_spend increases 20%?"
    """

    SYSTEM = (
        "You are a business analyst running what-if scenario analysis. "
        "Use statistical reasoning to project realistic outcomes. Return JSON only."
    )

    def simulate(
        self,
        scenario: str,
        profile: Dict,
        column_roles: Dict,
        dataset_name: str,
        df=None,
    ) -> Dict:
        """
        Run scenario simulation.

        Args:
            scenario: Natural language scenario (e.g. "increase revenue 15%")
            profile:  Dataset column profile
            column_roles: Detected column role mappings
            dataset_name: Dataset display name
            df: Optional DataFrame for statistical computation

        Returns:
            Dict with scenario_summary, projected_outcomes, confidence, chart
        """
        # Parse the scenario to extract variable + magnitude
        parsed = self._parse_scenario(scenario, profile, column_roles)

        stat_result = {}
        if df is not None and parsed.get("target_column"):
            stat_result = self._statistical_projection(
                df, parsed["target_column"], parsed.get("change_pct", 10)
            )

        ai_result = self._ai_project(scenario, profile, column_roles, dataset_name, stat_result)

        result = ai_result or self._fallback(scenario, parsed, stat_result)
        result["scenario_input"] = scenario
        result["parsed"] = parsed
        if stat_result:
            result["statistical_data"] = stat_result
        return result

    # ── Private ─────────────────────────────────────────────────────────────

    def _parse_scenario(self, scenario: str, profile: Dict, column_roles: Dict) -> Dict:
        """Extract target column and change magnitude from scenario text."""
        scenario_lower = scenario.lower()
        change_pct = 10.0  # default

        # Find change percentage
        import re
        pct_match = re.search(r"(\d+(?:\.\d+)?)\s*%", scenario_lower)
        if pct_match:
            change_pct = float(pct_match.group(1))

        # Find direction
        direction = 1
        if any(word in scenario_lower for word in ("decrease", "reduce", "cut", "drop", "decline")):
            direction = -1

        # Match column
        target_col = None
        for col in profile.get("columns", []):
            if col.get("mean") is not None:
                name_lower = col["name"].lower().replace("_", " ")
                if name_lower in scenario_lower or col["name"].lower() in scenario_lower:
                    target_col = col["name"]
                    break

        # Fall back to role-detected column
        if not target_col:
            role_priority = ["revenue", "sales", "quantity", "cost"]
            role_map = {v: k for k, v in column_roles.items()}
            for role in role_priority:
                if role in role_map:
                    target_col = role_map[role]
                    break

        return {
            "target_column": target_col,
            "change_pct": change_pct * direction,
            "direction": "increase" if direction > 0 else "decrease",
        }

    def _statistical_projection(self, df, column: str, change_pct: float) -> Dict:
        """Compute simple statistical projections using linear correlation."""
        try:
            import pandas as pd
            import numpy as np

            if column not in df.columns:
                return {}

            s = df[column].dropna()
            if not pd.api.types.is_numeric_dtype(s) or len(s) < 5:
                return {}

            current_mean = float(s.mean())
            current_total = float(s.sum())
            projected_mean = current_mean * (1 + change_pct / 100)
            projected_total = current_total * (1 + change_pct / 100)

            # Find correlated columns for secondary impact
            numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
            correlated_impacts = []
            for other_col in numeric_cols:
                if other_col == column:
                    continue
                try:
                    r = float(df[column].corr(df[other_col]))
                    if abs(r) > 0.4:
                        other_mean = float(df[other_col].mean())
                        secondary_change = r * (change_pct / 100) * 100
                        correlated_impacts.append({
                            "column": other_col,
                            "correlation": round(r, 3),
                            "estimated_change_pct": round(secondary_change, 1),
                            "current_mean": round(other_mean, 2),
                            "projected_mean": round(other_mean * (1 + secondary_change / 100), 2),
                        })
                except Exception:
                    pass

            return {
                "column": column,
                "change_pct": change_pct,
                "current_mean": round(current_mean, 2),
                "projected_mean": round(projected_mean, 2),
                "current_total": round(current_total, 2),
                "projected_total": round(projected_total, 2),
                "delta": round(projected_total - current_total, 2),
                "correlated_impacts": sorted(correlated_impacts, key=lambda x: -abs(x["correlation"]))[:4],
            }
        except Exception as e:
            logger.warning(f"Statistical projection error: {e}")
            return {}

    def _ai_project(
        self,
        scenario: str,
        profile: Dict,
        column_roles: Dict,
        dataset_name: str,
        stat_data: Dict,
    ) -> Optional[Dict]:
        col_names = [c["name"] for c in profile.get("columns", []) if c.get("mean") is not None]
        stat_context = ""
        if stat_data:
            stat_context = (
                f"\nStatistical baseline: {stat_data.get('column')} "
                f"current_mean={stat_data.get('current_mean')} "
                f"projected_mean={stat_data.get('projected_mean')} "
                f"change={stat_data.get('change_pct', 0):+.1f}%"
            )

        prompt = f"""Dataset: {dataset_name}
Numeric columns: {', '.join(col_names[:10])}
Column roles: {column_roles}
{stat_context}

Scenario: "{scenario}"

Analyze this what-if scenario and project outcomes.

Return JSON:
{{
  "scenario_summary": "one sentence describing the scenario",
  "projected_outcomes": [
    {{"metric": "column name", "current_estimate": 0.0, "projected_estimate": 0.0, "change_pct": 0.0, "confidence": "high|medium|low"}}
  ],
  "key_assumptions": ["assumption 1", "assumption 2"],
  "risks": ["risk 1", "risk 2"],
  "recommendation": "one sentence recommendation",
  "overall_confidence": "high|medium|low",
  "time_horizon": "short-term|medium-term|long-term"
}}"""

        raw = _ai_client.complete(self.SYSTEM, prompt, max_tokens=700, json_mode=True)
        if raw:
            return _parse_json(raw)
        return None

    def _fallback(self, scenario: str, parsed: Dict, stat_data: Dict) -> Dict:
        outcomes = []
        if stat_data:
            outcomes.append({
                "metric": stat_data.get("column", ""),
                "current_estimate": stat_data.get("current_mean", 0),
                "projected_estimate": stat_data.get("projected_mean", 0),
                "change_pct": stat_data.get("change_pct", 0),
                "confidence": "medium",
            })

        return {
            "scenario_summary": f"Scenario: {scenario}",
            "projected_outcomes": outcomes,
            "key_assumptions": ["Historical trends continue", "No major external disruptions"],
            "risks": ["Market volatility", "Execution challenges"],
            "recommendation": "Run a more detailed model with additional context for higher confidence.",
            "overall_confidence": "low",
            "time_horizon": "medium-term",
            "ai_available": False,
        }
