"""
KPI Detector
-------------
Automatically identifies key business metrics from column names, data types,
and semantic keywords. Enriches detected KPIs with computed aggregations.
"""

import logging
import re
from typing import Dict, List, Optional

from .ai_engine import _ai_client, _parse_json

logger = logging.getLogger("analytics")

# Semantic keyword groups mapped to KPI types
KPI_KEYWORDS: Dict[str, List[str]] = {
    "revenue":  ["revenue", "sales", "income", "earnings", "turnover", "gmv", "arr", "mrr"],
    "profit":   ["profit", "margin", "ebitda", "net_income", "gross_profit"],
    "cost":     ["cost", "expense", "spend", "cogs", "opex", "capex"],
    "quantity": ["quantity", "units", "orders", "transactions", "count", "volume"],
    "growth":   ["growth", "rate", "change", "delta", "increase"],
    "customer": ["customers", "users", "subscribers", "accounts", "churn", "retention", "nps", "csat"],
    "price":    ["price", "avg_order", "aov", "arpu", "ltv"],
}

ICON_MAP = {
    "revenue":  "attach_money",
    "profit":   "trending_up",
    "cost":     "trending_down",
    "quantity": "inventory_2",
    "growth":   "show_chart",
    "customer": "group",
    "price":    "local_offer",
    "numeric":  "bar_chart",
}

COLOR_MAP = {
    "revenue":  "success",
    "profit":   "primary",
    "cost":     "warning",
    "quantity": "info",
    "growth":   "primary",
    "customer": "success",
    "price":    "info",
    "numeric":  "secondary",
}


class KPIDetector:
    """
    Detects, classifies, and enriches KPIs from a dataset profile.
    """

    def detect(
        self,
        profile: Dict,
        column_roles: Dict,
        dataset_name: str,
        df=None,
        use_ai: bool = True,
    ) -> List[Dict]:
        """
        Returns a list of enriched KPI dicts.
        Each KPI has: name, column, value, formatted_value, type, icon, color, trend.
        """
        # Start with role-based detection
        kpis = self._from_roles(profile, column_roles)

        # Enrich with semantic matching on unmapped columns
        kpis = self._enrich_with_semantics(profile, kpis)

        # Compute actual values from data
        if df is not None:
            kpis = self._compute_values(kpis, df)
        else:
            kpis = self._values_from_profile(kpis, profile)

        # AI enhancement for better naming and classification
        if use_ai and _ai_client.is_available:
            ai_kpis = self._ai_detect(profile, column_roles, dataset_name)
            if ai_kpis:
                kpis = self._merge(kpis, ai_kpis)

        return kpis[:8]

    # ── Private ─────────────────────────────────────────────────────────────

    def _from_roles(self, profile: Dict, column_roles: Dict) -> List[Dict]:
        kpis = []
        seen = set()
        role_priority = ["revenue", "sales", "quantity", "volume", "cost", "customer", "price"]
        role_map = {v: k for k, v in column_roles.items()}

        for role in role_priority:
            col = role_map.get(role)
            if col and col not in seen:
                seen.add(col)
                kpis.append({
                    "column": col,
                    "name": role.replace("_", " ").title(),
                    "type": role,
                    "icon": ICON_MAP.get(role, "bar_chart"),
                    "color": COLOR_MAP.get(role, "secondary"),
                    "value": None,
                    "formatted_value": "—",
                    "trend": "flat",
                    "source": "role",
                })
        return kpis

    def _enrich_with_semantics(self, profile: Dict, existing: List[Dict]) -> List[Dict]:
        existing_cols = {k["column"] for k in existing}
        cols = profile.get("columns", [])

        for col in cols:
            if col.get("mean") is None:
                continue
            name = col["name"]
            if name in existing_cols:
                continue
            name_clean = name.lower().replace("_", " ").replace("-", " ")
            matched_type = None
            for kpi_type, keywords in KPI_KEYWORDS.items():
                if any(kw in name_clean for kw in keywords):
                    matched_type = kpi_type
                    break

            if matched_type:
                existing_cols.add(name)
                existing.append({
                    "column": name,
                    "name": self._humanize(name),
                    "type": matched_type,
                    "icon": ICON_MAP.get(matched_type, "bar_chart"),
                    "color": COLOR_MAP.get(matched_type, "secondary"),
                    "value": None,
                    "formatted_value": "—",
                    "trend": "flat",
                    "source": "semantic",
                })

        return existing

    def _compute_values(self, kpis: List[Dict], df) -> List[Dict]:
        import pandas as pd

        for kpi in kpis:
            col = kpi["column"]
            if col not in df.columns:
                continue
            s = df[col].dropna()
            if not pd.api.types.is_numeric_dtype(s) or len(s) == 0:
                continue
            total = float(s.sum())
            mean = float(s.mean())
            kpi_type = kpi.get("type", "numeric")

            # Use sum for volume/revenue types, mean for rate/price types
            if kpi_type in ("revenue", "sales", "quantity", "cost", "profit"):
                kpi["value"] = total
                kpi["formatted_value"] = self._format_number(total, kpi_type)
                kpi["avg_value"] = round(mean, 2)
            else:
                kpi["value"] = mean
                kpi["formatted_value"] = self._format_number(mean, kpi_type)

            # Simple trend: compare first half vs second half
            if len(s) >= 6:
                mid = len(s) // 2
                first_half = float(s.iloc[:mid].mean())
                second_half = float(s.iloc[mid:].mean())
                if second_half > first_half * 1.05:
                    kpi["trend"] = "up"
                elif second_half < first_half * 0.95:
                    kpi["trend"] = "down"
                else:
                    kpi["trend"] = "flat"

        return kpis

    def _values_from_profile(self, kpis: List[Dict], profile: Dict) -> List[Dict]:
        col_map = {c["name"]: c for c in profile.get("columns", [])}
        for kpi in kpis:
            col_data = col_map.get(kpi["column"], {})
            if col_data.get("mean") is not None:
                kpi["value"] = col_data["mean"]
                kpi["formatted_value"] = self._format_number(col_data["mean"], kpi.get("type", "numeric"))
        return kpis

    def _ai_detect(self, profile: Dict, column_roles: Dict, dataset_name: str) -> Optional[List[Dict]]:
        col_lines = []
        for col in profile.get("columns", [])[:15]:
            if col.get("mean") is not None:
                col_lines.append(f"  {col['name']}: mean={col['mean']:.2f} max={col.get('max_val', 0):.2f}")

        if not col_lines:
            return None

        prompt = f"""Dataset: {dataset_name}
Numeric columns:
{chr(10).join(col_lines)}

Identify up to 6 key business KPIs from these columns.
Return JSON array:
[
  {{"column": "exact_column_name", "name": "Human Readable KPI Name", "type": "revenue|profit|cost|quantity|customer|growth|price|numeric"}}
]

Return only the JSON array."""

        raw = _ai_client.complete(
            "You are a business analyst. Identify KPIs from dataset columns. Return JSON only.",
            prompt, max_tokens=400, json_mode=True,
        )
        if raw:
            parsed = _parse_json(raw)
            if isinstance(parsed, list):
                return parsed
        return None

    def _merge(self, stat_kpis: List[Dict], ai_kpis: List[Dict]) -> List[Dict]:
        """Merge AI KPI names into stat_kpis; add new ones from AI if missing."""
        stat_map = {k["column"]: k for k in stat_kpis}
        for ai_kpi in ai_kpis:
            col = ai_kpi.get("column")
            if not col:
                continue
            if col in stat_map:
                # Prefer AI-generated display names
                stat_map[col]["name"] = ai_kpi.get("name", stat_map[col]["name"])
                stat_map[col]["type"] = ai_kpi.get("type", stat_map[col]["type"])
            else:
                # New KPI from AI
                stat_map[col] = {
                    "column": col,
                    "name": ai_kpi.get("name", self._humanize(col)),
                    "type": ai_kpi.get("type", "numeric"),
                    "icon": ICON_MAP.get(ai_kpi.get("type", "numeric"), "bar_chart"),
                    "color": COLOR_MAP.get(ai_kpi.get("type", "numeric"), "secondary"),
                    "value": None,
                    "formatted_value": "—",
                    "trend": "flat",
                    "source": "ai",
                }
        return list(stat_map.values())

    @staticmethod
    def _humanize(col_name: str) -> str:
        return re.sub(r"[_\-]+", " ", col_name).strip().title()

    @staticmethod
    def _format_number(value: float, kpi_type: str) -> str:
        if kpi_type in ("revenue", "sales", "profit", "cost", "price"):
            if abs(value) >= 1_000_000:
                return f"${value/1_000_000:.1f}M"
            if abs(value) >= 1_000:
                return f"${value/1_000:.1f}K"
            return f"${value:,.2f}"
        if abs(value) >= 1_000_000:
            return f"{value/1_000_000:.1f}M"
        if abs(value) >= 1_000:
            return f"{value/1_000:.1f}K"
        return f"{value:,.2f}"
