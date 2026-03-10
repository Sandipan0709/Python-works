"""
DataPulse AI Engine — Rebuilt for World-Class Analytics
=========================================================
Architecture (Ask Data — 3-step pipeline):
  User Question
    -> Step 1: Build rich dataset context (columns, types, stats, samples)
    -> Step 2: AI generates structured JSON analysis plan
    -> Step 3: Backend executes plan safely with pandas
    -> Step 4: AI explains actual results with business insights
    -> Response: interpretation + chart + insights + follow-up questions

AutonomousAnalystEngine:
  Scans dataset automatically -> detects patterns, anomalies,
  correlations, KPIs, trends -> returns actionable insights.
"""

import hashlib
import json
import logging
import math
import re
import time
from typing import Any, Dict, List, Optional

from django.conf import settings

logger = logging.getLogger("ai_engine")

AI_MODEL = "llama-3.1-8b-instant"
MAX_RETRIES = 3
RETRY_DELAY = 1.0
DEFAULT_MAX_TOKENS = 1500


# ---------------------------------------------------------------------------
# Groq client (singleton)
# ---------------------------------------------------------------------------

class GroqClient:
    _instance = None
    _client = None
    _cached_key: Optional[str] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def _get_client(self):
        key = getattr(settings, "GROQ_API_KEY", "") or ""
        if key == self._cached_key:
            return self._client
        self._cached_key = key
        self._client = None
        if not key:
            logger.warning("GROQ_API_KEY not set — using rule-based fallback")
            return None
        try:
            from groq import Groq
            self._client = Groq(api_key=key)
            logger.info("Groq client ready")
        except ImportError:
            logger.error("groq package not installed. Run: pip install groq")
        except Exception as e:
            logger.error(f"Groq init failed: {e}")
        return self._client

    @property
    def is_available(self) -> bool:
        return self._get_client() is not None

    def complete(self, system, user, max_tokens=DEFAULT_MAX_TOKENS, temperature=0.3, json_mode=False):
        client = self._get_client()
        if client is None:
            return None
        if json_mode:
            user = user + "\n\nRespond with valid JSON only. No markdown, no extra text."
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        last_err = None
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                t0 = time.time()
                resp = client.chat.completions.create(
                    model=AI_MODEL, messages=messages, temperature=temperature, max_tokens=max_tokens,
                )
                elapsed = round(time.time() - t0, 3)
                content = resp.choices[0].message.content
                logger.info(f"Groq OK | attempt={attempt} latency={elapsed}s")
                self._log(elapsed, success=True)
                return content
            except Exception as e:
                last_err = e
                logger.warning(f"Groq attempt {attempt}/{MAX_RETRIES}: {e}")
                if attempt < MAX_RETRIES:
                    time.sleep(RETRY_DELAY * (2 ** (attempt - 1)))
        logger.error(f"Groq failed after {MAX_RETRIES} attempts: {last_err}")
        self._log(success=False, error=str(last_err))
        return None

    def _log(self, latency_s=0.0, success=True, error=""):
        try:
            from analytics.models import AIRequestLog
            AIRequestLog.objects.create(model=AI_MODEL, latency_s=latency_s, success=success, error_message=error[:500])
        except Exception:
            pass


_ai_client = GroqClient()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_json(text: str) -> Optional[Dict]:
    if not text:
        return None
    cleaned = re.sub(r"^```(?:json)?\n?", "", text.strip())
    cleaned = re.sub(r"\n?```$", "", cleaned).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    match = re.search(r'\{.*\}', cleaned, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError as e:
            logger.warning(f"JSON parse failed: {e} | snippet: {text[:200]}")
    return None


def _dataset_hash(dataset_name: str, column_names: List[str], row_count: int) -> str:
    key = f"{dataset_name}|{'|'.join(sorted(column_names))}|{row_count}"
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def _build_context(profile: Dict, column_roles: Dict, quality: Dict, name: str, rows: int) -> str:
    lines = [
        f"Dataset: {name}",
        f"Rows: {rows:,} | Columns: {len(profile.get('columns', []))}",
        f"Quality: {quality.get('quality_score', 'N/A')}/100 | Missing: {quality.get('missing_values_pct', 0):.1f}%",
    ]
    if column_roles:
        lines.append("Roles: " + ", ".join(f"{v}={k}" for k, v in column_roles.items()))
    lines.append("Columns:")
    for col in profile.get("columns", [])[:20]:
        n, dt = col.get("name", ""), col.get("dtype", "")
        desc = f"  {n} [{dt}]"
        if col.get("mean") is not None:
            desc += f" mean={col['mean']:.2f} std={col.get('std', 0):.2f} min={col.get('min_val', 0):.2f} max={col.get('max_val', 0):.2f}"
            if col.get("skewness") and abs(col["skewness"]) > 1:
                desc += f" skew={col['skewness']:.2f}"
        elif col.get("top_values"):
            tops = list(col["top_values"].items())[:3]
            desc += " top=[" + ", ".join(f"{k}:{v}" for k, v in tops) + "]"
        elif col.get("min_date"):
            desc += f" range={col['min_date'][:10]}->{col['max_date'][:10]}"
        lines.append(desc)
    corr = profile.get("correlation_matrix", {})
    seen: set = set()
    high = []
    for a, row in corr.items():
        for b, v in row.items():
            pair = f"{min(a,b)}:{max(a,b)}"
            if a != b and pair not in seen and isinstance(v, (int, float)) and not math.isnan(float(v)) and abs(float(v)) > 0.6:
                seen.add(pair)
                high.append((a, b, float(v)))
    if high:
        lines.append("Strong correlations:")
        for a, b, v in sorted(high, key=lambda x: -abs(x[2]))[:5]:
            lines.append(f"  {a} <-> {b}: r={v:.2f}")
    return "\n".join(lines)


def _build_rich_context(profile: Dict, column_roles: Dict, dataset_name: str, row_count: int) -> str:
    """Detailed context with column types, stats and sample values for NL query prompts."""
    quality = profile.get("quality", {})
    lines = [
        f"DATASET: {dataset_name}",
        f"Total rows: {row_count:,}",
        f"Total columns: {len(profile.get('columns', []))}",
    ]
    if column_roles:
        role_desc = ", ".join(f"{v} is '{k}'" for k, v in column_roles.items())
        lines.append(f"Detected roles: {role_desc}")
    lines.append("")
    lines.append("COLUMNS (use exact names in your analysis plan):")
    numeric_cols, categorical_cols, date_cols = [], [], []
    for col in profile.get("columns", []):
        n = col.get("name", "")
        dt = col.get("dtype", "unknown")
        if col.get("mean") is not None:
            numeric_cols.append(n)
            mn, mx, avg, std = col.get("min_val", 0), col.get("max_val", 0), col.get("mean", 0), col.get("std", 0)
            lines.append(f"  '{n}' [numeric] mean={avg:.2f}, std={std:.2f}, min={mn:.2f}, max={mx:.2f}")
        elif col.get("min_date"):
            date_cols.append(n)
            lines.append(f"  '{n}' [date] range={col['min_date'][:10]} to {col['max_date'][:10]}")
        elif col.get("top_values"):
            categorical_cols.append(n)
            tops = list(col["top_values"].keys())[:5]
            lines.append(f"  '{n}' [categorical] sample values: {tops}")
        else:
            lines.append(f"  '{n}' [{dt}]")
    lines.append("")
    lines.append(f"Numeric columns: {numeric_cols}")
    lines.append(f"Categorical columns: {categorical_cols}")
    lines.append(f"Date columns: {date_cols}")
    corr = profile.get("correlation_matrix", {})
    seen: set = set()
    high_corr = []
    for a, row in corr.items():
        for b, v in row.items():
            pair = f"{min(a,b)}:{max(a,b)}"
            if a != b and pair not in seen and isinstance(v, (int, float)) and not math.isnan(float(v)) and abs(float(v)) > 0.5:
                seen.add(pair)
                high_corr.append((a, b, float(v)))
    if high_corr:
        lines.append("")
        lines.append("Notable correlations:")
        for a, b, v in sorted(high_corr, key=lambda x: -abs(x[2]))[:4]:
            lines.append(f"  '{a}' and '{b}': r={v:.2f}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# generate_full_ai_analysis + fallback (unchanged from original)
# ---------------------------------------------------------------------------

def generate_full_ai_analysis(profile, column_roles, dataset_name, row_count):
    quality = profile.get("quality", {})
    context = _build_context(profile, column_roles, quality, dataset_name, row_count)
    system = "You are a senior data analyst. Analyze datasets and return structured JSON business intelligence. Be specific — use actual column names and numbers. Be concise and professional."
    prompt = f"""{context}

Return a JSON object with exactly these keys:

{{
  "executive_summary": "2-3 sentence summary of what this dataset represents",
  "data_narrative": "4-5 sentence paragraph describing trends and patterns",
  "key_findings": [
    {{"finding": "specific insight", "impact": "high|medium|low", "metric": "relevant number or %"}}
  ],
  "recommendations": [
    {{"action": "specific action", "rationale": "why", "priority": "immediate|short_term|long_term"}}
  ],
  "risk_factors": ["risk 1", "risk 2"],
  "kpi_candidates": [
    {{"column": "column_name", "kpi_name": "display name", "type": "revenue|volume|ratio|date"}}
  ],
  "anomaly_summary": "one sentence on any data quality or value anomalies",
  "chart_suggestions": [
    {{"chart_type": "bar|line|pie|scatter|histogram", "x_column": "col", "y_column": "col", "title": "chart title"}}
  ]
}}

Return only valid JSON."""
    raw = _ai_client.complete(system, prompt, max_tokens=1500, json_mode=True)
    if raw:
        parsed = _parse_json(raw)
        if parsed:
            parsed["ai_available"] = True
            return parsed
    return _fallback_full_analysis(profile, column_roles, dataset_name, row_count)


def _fallback_full_analysis(profile, column_roles, dataset_name, row_count):
    quality = profile.get("quality", {})
    numeric_cols = [c["name"] for c in profile.get("columns", []) if c.get("mean") is not None]
    findings = []
    if numeric_cols:
        findings.append({"finding": f"{len(numeric_cols)} numeric columns available for analysis", "impact": "medium", "metric": str(len(numeric_cols))})
    if quality.get("missing_values_pct", 0) > 5:
        findings.append({"finding": f"Data has {quality['missing_values_pct']:.1f}% missing values", "impact": "high", "metric": f"{quality['missing_values_pct']:.1f}%"})
    kpis = [{"column": k, "kpi_name": v.replace("_", " ").title(), "type": v} for k, v in column_roles.items()]
    return {
        "executive_summary": f"Dataset '{dataset_name}' contains {row_count:,} rows across {len(profile.get('columns', []))} columns.",
        "data_narrative": "Rule-based analysis active. Configure GROQ_API_KEY for AI-powered narrative insights.",
        "key_findings": findings,
        "recommendations": [{"action": "Review data quality issues before analysis", "rationale": "Clean data improves accuracy", "priority": "immediate"}],
        "risk_factors": ["Missing values may skew statistical results"],
        "kpi_candidates": kpis,
        "anomaly_summary": "Statistical analysis only — AI anomaly detection requires API key.",
        "chart_suggestions": [],
        "ai_available": False,
    }


# ---------------------------------------------------------------------------
# Public API — signatures unchanged
# ---------------------------------------------------------------------------

def generate_dataset_insights(profile, column_roles, dataset_name, row_count):
    return AIInsightEngine().generate_full_report(profile, column_roles, dataset_name, row_count)

def explain_forecast(labels, actual_values, forecast_values, forecast_labels, metric_name="Revenue", context=""):
    return ForecastExplainer().explain(labels=labels, actual_values=actual_values, forecast_values=forecast_values, forecast_labels=forecast_labels, metric_name=metric_name, context=context)

def detect_anomalies(profile, column_roles, dataset_name, statistical_anomalies=None):
    return AnomalyExplainer().detect_and_explain(profile=profile, column_roles=column_roles, dataset_name=dataset_name, statistical_anomalies=statistical_anomalies or [])

def answer_data_question(question, profile, column_roles, dataset_name, df_summary=None):
    return NLQueryEngine().query(question=question, profile=profile, column_roles=column_roles, dataset_name=dataset_name, df_summary=df_summary or {})


# ---------------------------------------------------------------------------
# AIInsightEngine
# ---------------------------------------------------------------------------

class AIInsightEngine:
    def generate_full_report(self, profile, column_roles, dataset_name, row_count):
        col_names = [c.get("name", "") for c in profile.get("columns", [])]
        cache_key = _dataset_hash(dataset_name, col_names, row_count)
        try:
            from analytics.models import AIReportCache
            cached = AIReportCache.objects.filter(hash_key=cache_key).first()
            if cached and cached.report.get("ai_available"):
                logger.info(f"Cache hit for '{dataset_name}' [{cache_key}]")
                return cached.report
        except Exception:
            pass
        result = generate_full_ai_analysis(profile, column_roles, dataset_name, row_count)
        try:
            from analytics.models import AIReportCache
            AIReportCache.objects.update_or_create(hash_key=cache_key, defaults={"report": result, "dataset_name": dataset_name})
        except Exception:
            pass
        return result


# ---------------------------------------------------------------------------
# ForecastExplainer
# ---------------------------------------------------------------------------

class ForecastExplainer:
    SYSTEM = "You are a financial analyst. Explain forecast data in plain business language. Return JSON only."

    def explain(self, labels, actual_values, forecast_values, forecast_labels, metric_name="Revenue", context=""):
        if not actual_values:
            return self._fallback(metric_name, [], [])
        last, first = actual_values[-1], actual_values[0]
        hist_pct = ((last - first) / abs(first) * 100) if first else 0
        fcast_end = forecast_values[-1] if forecast_values else last
        fcast_pct = ((fcast_end - last) / abs(last) * 100) if last else 0
        prompt = f"""Metric: {metric_name}
Historical ({len(actual_values)} periods): recent={[round(v,2) for v in actual_values[-6:]]} trend={hist_pct:+.1f}%
Forecast ({len(forecast_values)} periods): values={[round(v,2) for v in forecast_values]} projected={fcast_pct:+.1f}%
{f"Context: {context}" if context else ""}
Return JSON: {{"headline":"...","narrative":"...","trend_assessment":"positive|negative|flat|volatile","key_drivers":["..."],"confidence_note":"...","action_items":[{{"action":"...","urgency":"immediate|monitor|plan-ahead"}}],"risk_scenarios":["...","..."]}}"""
        raw = _ai_client.complete(self.SYSTEM, prompt, max_tokens=600, json_mode=True)
        if raw:
            result = _parse_json(raw)
            if result:
                result["ai_available"] = True
                result["forecast_change_pct"] = round(fcast_pct, 2)
                result["historical_change_pct"] = round(hist_pct, 2)
                return result
        return self._fallback(metric_name, actual_values, forecast_values)

    def _fallback(self, metric_name, actual, forecast):
        last = actual[-1] if actual else 0
        end = forecast[-1] if forecast else last
        change = ((end - last) / abs(last) * 100) if last else 0
        direction = "grow" if change > 0 else "decline" if change < 0 else "remain stable"
        return {"headline": f"{metric_name} is forecast to {direction} {abs(change):.1f}%.", "narrative": "Rule-based forecast. Configure GROQ_API_KEY for AI-powered explanations.", "trend_assessment": "positive" if change > 2 else "negative" if change < -2 else "flat", "key_drivers": ["Historical trend", "Seasonal patterns"], "confidence_note": "Confidence increases with more historical data.", "action_items": [{"action": "Monitor actuals vs forecast", "urgency": "monitor"}], "risk_scenarios": ["Stronger demand (upside)", "Market disruption (downside)"], "ai_available": False, "forecast_change_pct": round(change, 2), "historical_change_pct": 0}


# ---------------------------------------------------------------------------
# AnomalyExplainer
# ---------------------------------------------------------------------------

class AnomalyExplainer:
    SYSTEM = "You are a data quality expert. Analyze anomalies and return JSON only."

    def detect_and_explain(self, profile, column_roles, dataset_name, statistical_anomalies):
        detected = self._detect(profile)
        all_anomalies = statistical_anomalies + detected
        if not all_anomalies:
            return {"anomalies": [], "overall_severity": "none", "summary": f"No significant anomalies in '{dataset_name}'.", "business_explanation": "Dataset shows normal distribution patterns.", "recommendations": [], "ai_available": _ai_client.is_available}
        context = _build_context(profile, column_roles, profile.get("quality", {}), dataset_name, profile.get("quality", {}).get("total_rows", 0))
        anomaly_list = "\n".join(f"  [{a.get('type')}] {a.get('column')}: {a.get('description')}" for a in all_anomalies[:10])
        prompt = f"""Dataset: {dataset_name}\n{context[:600]}\nAnomalies:\n{anomaly_list}\nReturn JSON: {{"overall_severity":"critical|high|medium|low","summary":"...","business_explanation":"...","root_cause_hypotheses":["..."],"recommendations":[{{"action":"...","priority":"immediate|investigate|monitor"}}]}}"""
        raw = _ai_client.complete(self.SYSTEM, prompt, max_tokens=700, json_mode=True)
        if raw:
            result = _parse_json(raw)
            if result:
                result["anomalies"] = all_anomalies
                result["ai_available"] = True
                return result
        return {"anomalies": all_anomalies, "overall_severity": self._severity(all_anomalies), "summary": f"{len(all_anomalies)} anomalies detected in '{dataset_name}'.", "business_explanation": "Statistical anomalies found. Configure GROQ_API_KEY for AI explanations.", "root_cause_hypotheses": ["Data entry errors", "Seasonal effects", "System issues"], "recommendations": [{"action": "Investigate high-severity anomalies", "priority": "immediate"}], "ai_available": False}

    def _detect(self, profile):
        anomalies = []
        for col in profile.get("columns", []):
            if col.get("mean") is None:
                continue
            name = col["name"]
            mean, std = col.get("mean", 0), col.get("std", 0)
            if std and std > 0:
                for val, label in [(col.get("max_val", 0), "extreme_high"), (col.get("min_val", 0), "extreme_low")]:
                    z = abs(val - mean) / std
                    if z > 4:
                        anomalies.append({"column": name, "type": label, "description": f"{'Max' if 'high' in label else 'Min'} value ({val:.2f}) is {z:.1f}s from mean ({mean:.2f})", "severity": "high" if z > 6 else "medium", "value": val, "z_score": round(z, 2)})
            skew = col.get("skewness", 0) or 0
            if abs(skew) > 3:
                anomalies.append({"column": name, "type": "high_skewness", "description": f"Extreme skewness ({skew:.2f})", "severity": "medium", "value": skew, "z_score": None})
        for col_name, miss_pct in profile.get("quality", {}).get("column_missing_pct", {}).items():
            if miss_pct > 30:
                anomalies.append({"column": col_name, "type": "excessive_nulls", "description": f"{miss_pct:.1f}% missing values", "severity": "high" if miss_pct > 60 else "medium", "value": miss_pct, "z_score": None})
        return anomalies

    def _severity(self, anomalies):
        levels = [a.get("severity", "low") for a in anomalies]
        if "high" in levels:
            return "high"
        return "medium" if "medium" in levels else "low"


# ---------------------------------------------------------------------------
# RecommendationEngine
# ---------------------------------------------------------------------------

class RecommendationEngine:
    SYSTEM = "You are a business strategy consultant. Return actionable recommendations as JSON only."

    def generate(self, profile, column_roles, dataset_name, ai_report=None, row_count=0):
        if ai_report and ai_report.get("recommendations"):
            return {"recommendations": ai_report["recommendations"], "ai_available": ai_report.get("ai_available", False)}
        quality = profile.get("quality", {})
        context = _build_context(profile, column_roles, quality, dataset_name, quality.get("total_rows", 0))
        prompt = f"""{context}\nReturn JSON with 4-6 recommendations:\n{{"recommendations":[{{"category":"Revenue|Operations|Data Quality|Risk|Growth","action":"...","rationale":"...","expected_impact":"...","priority":"immediate|short_term|long_term"}}],"overall_strategy":"..."}}"""
        raw = _ai_client.complete(self.SYSTEM, prompt, max_tokens=900, json_mode=True)
        if raw:
            result = _parse_json(raw)
            if result:
                result["ai_available"] = True
                return result
        return {"recommendations": [{"category": "Data Quality", "action": "Address missing values", "rationale": f"{quality.get('missing_values_pct', 0):.1f}% data missing", "expected_impact": "Improves accuracy", "priority": "immediate"}], "overall_strategy": "Focus on data quality before strategic analysis.", "ai_available": False}


# ---------------------------------------------------------------------------
# ChartSuggester
# ---------------------------------------------------------------------------

class ChartSuggester:
    def suggest(self, profile, column_roles, dataset_name):
        col_names = [c.get("name", "") for c in profile.get("columns", [])]
        rows = profile.get("quality", {}).get("total_rows", 0)
        cache_key = _dataset_hash(dataset_name, col_names, rows)
        try:
            from analytics.models import AIReportCache
            cached = AIReportCache.objects.filter(hash_key=cache_key).first()
            if cached and cached.report.get("chart_suggestions"):
                return {"charts": cached.report["chart_suggestions"], "ai_available": True}
        except Exception:
            pass
        return self._rule_based(profile, column_roles)

    def _rule_based(self, profile, column_roles):
        numeric = [c["name"] for c in profile.get("columns", []) if c.get("mean") is not None]
        categorical = [c["name"] for c in profile.get("columns", []) if c.get("top_values")]
        dates = [c["name"] for c in profile.get("columns", []) if c.get("min_date")]
        charts = []
        if dates and numeric:
            charts.append({"chart_type": "line", "x_column": dates[0], "y_column": numeric[0], "title": f"{numeric[0]} over Time"})
        if categorical and numeric:
            charts.append({"chart_type": "bar", "x_column": categorical[0], "y_column": numeric[0], "title": f"{numeric[0]} by {categorical[0]}"})
        if len(numeric) >= 2:
            charts.append({"chart_type": "scatter", "x_column": numeric[0], "y_column": numeric[1], "title": f"{numeric[0]} vs {numeric[1]}"})
        if numeric:
            charts.append({"chart_type": "histogram", "x_column": numeric[0], "y_column": None, "title": f"Distribution of {numeric[0]}"})
        return {"charts": charts, "ai_available": False}


# ---------------------------------------------------------------------------
# Utility functions
# ---------------------------------------------------------------------------

def compute_dataset_health_score(profile, row_count):
    quality = profile.get("quality", {})
    score = 100
    issues = []
    missing = quality.get("missing_values_pct", 0)
    if missing > 0:
        score -= min(30, missing * 1.5)
        issues.append(f"{missing:.1f}% missing values")
    dups = quality.get("duplicate_rows", 0)
    if dups and row_count:
        dup_pct = dups / row_count * 100
        if dup_pct > 0:
            score -= min(20, dup_pct * 2)
            issues.append(f"{dups:,} duplicate rows ({dup_pct:.1f}%)")
    if row_count < 100:
        score -= 15
        issues.append("Small dataset (< 100 rows)")
    elif row_count < 1000:
        score -= 5
    col_count = len(profile.get("columns", []))
    if col_count < 3:
        score -= 10
        issues.append("Very few columns")
    score = max(0, round(score, 1))
    return {"score": score, "grade": "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F", "issues": issues, "row_count": row_count, "column_count": col_count}


def detect_kpis(profile, column_roles):
    kpis = []
    role_map = {v: k for k, v in column_roles.items()}
    seen = set()
    for role in ("revenue", "sales", "quantity", "volume"):
        col_name = role_map.get(role)
        if col_name and col_name not in seen:
            col = next((c for c in profile.get("columns", []) if c["name"] == col_name), None)
            if col and col.get("mean") is not None:
                kpis.append({"name": role.title(), "column": col_name, "value": col["mean"], "type": "currency"})
                seen.add(col_name)
    for col in profile.get("columns", []):
        if col.get("mean") is not None and col["name"] not in seen:
            kpis.append({"name": col["name"].replace("_", " ").title(), "column": col["name"], "value": col["mean"], "type": "numeric"})
            seen.add(col["name"])
            if len(kpis) >= 6:
                break
    return kpis


# ---------------------------------------------------------------------------
# NLQueryEngine — REBUILT: 3-step pipeline
# ---------------------------------------------------------------------------

class NLQueryEngine:
    """
    World-class AI analytics pipeline:
    Step 1: Build rich dataset context (schema + stats + samples)
    Step 2: AI generates a structured JSON analysis plan
    Step 3: Backend executes the plan safely with pandas
    Step 4: AI explains the actual results with business insights
    """

    PLAN_SYSTEM = (
        "You are a professional data analyst assistant. "
        "A user will ask a question about their dataset. "
        "Return a JSON analysis plan describing how to compute the answer using pandas. "
        "Do NOT guess answers — describe the computation. The backend executes against real data."
    )

    EXPLAIN_SYSTEM = (
        "You are a senior data analyst. "
        "You just computed results from a real dataset. "
        "Explain the results clearly with specific numbers, business insights, and actionable follow-ups. "
        "Return JSON only."
    )

    def query(self, question, profile, column_roles, dataset_name, df_summary=None):
        """Step 1+2: Context + AI generates analysis plan."""
        context = _build_rich_context(profile, column_roles, dataset_name, profile.get("quality", {}).get("total_rows", 0))
        prompt = f"""{context}

USER QUESTION: "{question}"

Return a JSON analysis plan:
{{
  "interpretation": "what the user is asking for",
  "analysis_plan": {{
    "type": "summary|groupby|top_n|distribution|correlation|time_series|filter|count|unsupported",
    "column": "primary numeric column (exact name from schema above)",
    "column2": "second column if needed",
    "group_by": "categorical or date column to group by (exact name)",
    "aggregation": "sum|mean|count|max|min",
    "limit": 10
  }},
  "chart_type": "bar|line|scatter|histogram|pie|heatmap|none",
  "chart_title": "descriptive chart title",
  "preliminary_answer": "expected answer based on dataset structure",
  "follow_up_questions": ["question 1", "question 2", "question 3"],
  "business_context": "why this analysis matters"
}}

RULES: Only use column names that exist exactly in the schema. For time trends use type time_series with date as group_by. For top items use top_n."""

        raw = _ai_client.complete(self.PLAN_SYSTEM, prompt, max_tokens=800, json_mode=True)
        if raw:
            plan = _parse_json(raw)
            if plan and isinstance(plan, dict):
                ap = plan.get("analysis_plan", {})
                plan["pandas_operation"] = {
                    "type": ap.get("type", "unsupported"),
                    "column": ap.get("column"),
                    "column2": ap.get("column2"),
                    "group_by": ap.get("group_by"),
                    "agg": ap.get("aggregation", "sum"),
                    "n": ap.get("limit", 10),
                }
                plan["chart_suggestion"] = plan.get("chart_type", "none")
                plan["answer_text"] = plan.get("preliminary_answer", "")
                plan["ai_available"] = True
                plan["raw_question"] = question
                return plan

        return self._rule_based_plan(question, profile, column_roles, dataset_name)

    def execute_and_explain(self, plan, df, dataset_name=""):
        """Step 3+4: Execute plan then ask AI to explain real results."""
        execution = self.execute_operation(plan, df)
        plan["execution"] = execution

        if (execution.get("result_type") not in ("error", "message", "unknown", None)
                and _ai_client.is_available):
            explanation = self._explain_results(
                question=plan.get("raw_question", ""),
                result_type=execution.get("result_type", ""),
                data=execution.get("data", {}),
                dataset_name=dataset_name,
            )
            if explanation:
                plan["answer_text"] = explanation.get("answer_text", plan.get("answer_text", ""))
                plan["business_insight"] = explanation.get("business_insight", "")
                plan["trends"] = explanation.get("trends", [])
                plan["anomalies_found"] = explanation.get("anomalies_found", [])
                plan["follow_up_questions"] = explanation.get("follow_up_questions", plan.get("follow_up_questions", []))
                plan["explained_by_ai"] = True

        return plan

    def _explain_results(self, question, result_type, data, dataset_name):
        """Step 4: Ask AI to explain actual computed results."""
        data_str = json.dumps(data, default=str)[:1500]
        prompt = f"""Dataset: {dataset_name}
User asked: "{question}"
Analysis type: {result_type}
Actual computed results: {data_str}

Based on these ACTUAL results, return JSON:
{{
  "answer_text": "clear specific answer using actual numbers from results",
  "business_insight": "2-3 sentences on business meaning and implications",
  "trends": ["trend 1 from data", "trend 2"],
  "anomalies_found": ["any unusual patterns found"],
  "follow_up_questions": ["intelligent follow-up 1", "intelligent follow-up 2", "intelligent follow-up 3"]
}}
Use specific numbers. Be concise and actionable."""
        raw = _ai_client.complete(self.EXPLAIN_SYSTEM, prompt, max_tokens=600, json_mode=True)
        if raw:
            return _parse_json(raw)
        return {}

    def _rule_based_plan(self, question, profile, column_roles, dataset_name):
        """Fallback when AI unavailable."""
        q = question.lower()
        numeric_cols = [c["name"] for c in profile.get("columns", []) if c.get("mean") is not None]
        cat_cols = [c["name"] for c in profile.get("columns", []) if c.get("top_values")]
        date_cols = [c["name"] for c in profile.get("columns", []) if c.get("min_date")]
        rev_col = column_roles.get("revenue") or column_roles.get("sales") or (numeric_cols[0] if numeric_cols else None)
        cat_col = column_roles.get("category") or column_roles.get("region") or (cat_cols[0] if cat_cols else None)
        date_col = column_roles.get("date") or (date_cols[0] if date_cols else None)
        op_type, group_by, chart_type = "summary", None, "bar"
        if any(w in q for w in ["top", "highest", "most", "best", "largest"]):
            op_type, group_by = "top_n", cat_col
        elif any(w in q for w in ["trend", "over time", "monthly", "weekly", "daily", "time"]):
            op_type, group_by, chart_type = "time_series", date_col, "line"
        elif any(w in q for w in ["by", "group", "per", "each", "compare", "breakdown"]):
            op_type, group_by = "groupby", cat_col
        elif any(w in q for w in ["distribution", "histogram", "spread"]):
            op_type, chart_type = "distribution", "histogram"
        elif any(w in q for w in ["correlation", "relationship", "vs"]):
            op_type, chart_type = "correlation", "scatter"
        elif any(w in q for w in ["missing", "null"]):
            op_type = "filter"
        elif any(w in q for w in ["count", "how many"]):
            op_type = "count"
        return {
            "interpretation": question,
            "analysis_plan": {"type": op_type, "column": rev_col, "group_by": group_by, "aggregation": "sum", "limit": 10},
            "pandas_operation": {"type": op_type, "column": rev_col, "column2": None, "group_by": group_by, "agg": "sum", "n": 10},
            "chart_suggestion": chart_type, "chart_type": chart_type, "chart_title": question[:50],
            "answer_text": "Computing... (AI unavailable, using rule-based mode)",
            "preliminary_answer": "Computing...",
            "follow_up_questions": [], "business_context": "",
            "ai_available": False, "raw_question": question,
        }

    def execute_operation(self, plan, df):
        """Execute analysis plan against DataFrame."""
        import pandas as pd
        from analytics.engine import safe_serialize, ChartDataBuilder

        op = plan.get("pandas_operation", {})
        op_type = op.get("type", "unsupported")
        col = op.get("column")
        col2 = op.get("column2")
        group_by = op.get("group_by")
        agg = op.get("agg", "sum")
        n = int(op.get("n") or 10)
        chart_type = plan.get("chart_suggestion", "none")
        chart_title = plan.get("chart_title", "")
        builder = ChartDataBuilder()
        COLORS = ["#6366f1","#f43f5e","#06b6d4","#10b981","#f59e0b","#8b5cf6","#ec4899","#14b8a6","#f97316","#84cc16"]

        try:
            if op_type == "unsupported" or not isinstance(df, pd.DataFrame):
                return {"result_type": "message", "data": plan.get("answer_text", ""), "chart": {}}

            # Fuzzy-match column names
            col = self._fuzzy_col(col, df.columns.tolist())
            col2 = self._fuzzy_col(col2, df.columns.tolist())
            group_by = self._fuzzy_col(group_by, df.columns.tolist())

            result = {"result_type": "unknown", "data": {}, "chart": {}, "error": None}

            if op_type == "summary":
                if col:
                    s = df[col].dropna()
                    if pd.api.types.is_numeric_dtype(s):
                        result["data"] = safe_serialize({"column": col, "count": int(s.count()), "total": round(float(s.sum()), 4), "mean": round(float(s.mean()), 4), "median": round(float(s.median()), 4), "std": round(float(s.std()), 4), "min": round(float(s.min()), 4), "max": round(float(s.max()), 4)})
                        result["result_type"] = "stats"
                        if chart_type == "histogram":
                            result["chart"] = builder.histogram_chart(df, col)
                    else:
                        vc = s.value_counts().head(n)
                        result["data"] = safe_serialize({"column": col, "value_counts": {str(k): int(v) for k, v in vc.items()}})
                        result["result_type"] = "value_counts"
                else:
                    result["data"] = safe_serialize(df.describe(include="all").fillna("").to_dict())
                    result["result_type"] = "dataframe_summary"

            elif op_type in ("groupby", "time_series") and group_by and col:
                agg_fn = {"sum": "sum","mean": "mean","count": "count","max": "max","min": "min"}.get(agg, "sum")
                if not pd.api.types.is_numeric_dtype(df[col]):
                    return {"result_type": "error", "data": {}, "chart": {}, "error": f"Column '{col}' is not numeric"}
                grouped = df.groupby(group_by)[col].agg(agg_fn).sort_values(ascending=False).head(n)
                if op_type == "time_series":
                    try:
                        tmp = df.copy()
                        tmp[group_by] = pd.to_datetime(tmp[group_by], errors="coerce")
                        tmp = tmp.dropna(subset=[group_by])
                        tmp["_p"] = tmp[group_by].dt.to_period("M").astype(str)
                        grouped = tmp.groupby("_p")[col].agg(agg_fn).sort_index().tail(24)
                    except Exception:
                        pass
                result["data"] = safe_serialize({"grouped": {str(k): round(float(v), 2) for k, v in grouped.items()}, "group_by": group_by, "column": col, "agg": agg, "total": round(float(df[col].sum()), 2)})
                result["result_type"] = "grouped"
                labels = [str(k) for k in grouped.index.tolist()]
                values = grouped.round(2).tolist()
                ct = "line" if op_type == "time_series" else ("pie" if chart_type == "pie" else "bar")
                datasets = [{"label": f"{agg}({col})", "data": values, "borderColor": COLORS[0], "backgroundColor": "rgba(99,102,241,0.15)", "fill": True, "tension": 0.4}] if ct == "line" else [{"label": f"{agg}({col})", "data": values, "backgroundColor": COLORS[:len(grouped)]}]
                result["chart"] = safe_serialize({"labels": labels, "datasets": datasets, "chart_type": ct, "title": chart_title})

            elif op_type == "top_n" and col:
                if group_by and group_by in df.columns:
                    if pd.api.types.is_numeric_dtype(df[col]):
                        top = df.groupby(group_by)[col].sum().nlargest(n)
                    else:
                        top = df[group_by].value_counts().head(n)
                    data_items = [(str(k), round(float(v), 2)) for k, v in top.items()]
                else:
                    if pd.api.types.is_numeric_dtype(df[col]):
                        top = df[col].nlargest(n)
                        data_items = [(f"#{i+1}", round(float(v), 2)) for i, v in enumerate(top)]
                    else:
                        top = df[col].value_counts().head(n)
                        data_items = [(str(k), int(v)) for k, v in top.items()]
                result["data"] = safe_serialize({"top": [{"label": k, "value": v} for k, v in data_items]})
                result["result_type"] = "top_n"
                result["chart"] = safe_serialize({"labels": [i[0] for i in data_items], "datasets": [{"label": col, "data": [i[1] for i in data_items], "backgroundColor": COLORS[:n]}], "chart_type": "bar", "options": {"indexAxis": "y"}, "title": chart_title})

            elif op_type == "distribution" and col:
                result["chart"] = builder.histogram_chart(df, col)
                s = df[col].dropna()
                result["data"] = safe_serialize({"column": col, "mean": round(float(s.mean()), 4) if pd.api.types.is_numeric_dtype(s) else None, "unique_values": int(s.nunique()), "null_pct": round(float(s.isna().mean() * 100), 2)})
                result["result_type"] = "distribution"

            elif op_type == "correlation":
                if col and col2 and col in df.columns and col2 in df.columns:
                    r = float(df[col].corr(df[col2]))
                    interp = "strong positive" if r > 0.7 else "moderate positive" if r > 0.4 else "weak/no" if abs(r) <= 0.4 else "moderate negative" if r > -0.7 else "strong negative"
                    result["data"] = safe_serialize({"col1": col, "col2": col2, "correlation": round(r, 4), "interpretation": interp})
                    result["result_type"] = "correlation_pair"
                    if chart_type == "scatter":
                        result["chart"] = builder.scatter_chart(df, col, col2)
                else:
                    result["chart"] = builder.correlation_heatmap(df)
                    result["result_type"] = "correlation_matrix"

            elif op_type == "count":
                if col:
                    vc = df[col].value_counts().head(n)
                    result["data"] = safe_serialize({str(k): int(v) for k, v in vc.items()})
                    result["result_type"] = "value_counts"
                    result["chart"] = safe_serialize({"labels": list(result["data"].keys())[:n], "datasets": [{"data": list(result["data"].values())[:n], "backgroundColor": COLORS}], "chart_type": "doughnut" if len(result["data"]) <= 6 else "bar", "title": chart_title})
                else:
                    result["data"] = {"total_rows": len(df), "total_columns": len(df.columns)}
                    result["result_type"] = "count"

            elif op_type == "filter" and col:
                null_count = int(df[col].isna().sum())
                result["data"] = safe_serialize({"column": col, "null_count": null_count, "null_pct": round(null_count / len(df) * 100, 2), "non_null_count": len(df) - null_count})
                result["result_type"] = "null_analysis"

            return result

        except Exception as e:
            logger.exception(f"NL query execution error: {e}")
            return {"result_type": "error", "data": {}, "chart": {}, "error": str(e)}

    def _fuzzy_col(self, target, columns):
        if not target:
            return None
        t = target.lower().strip()
        for c in columns:
            if c.lower() == t:
                return c
        for c in columns:
            if t in c.lower() or c.lower() in t:
                return c
        return None


# ---------------------------------------------------------------------------
# AutonomousAnalystEngine — NEW
# ---------------------------------------------------------------------------

class AutonomousAnalystEngine:
    """
    Autonomous AI Analyst Mode.
    Automatically scans a dataset and discovers KPIs, correlations,
    anomalies, distribution patterns, top performers, and trends.
    """

    SYSTEM = (
        "You are a senior data analyst performing autonomous dataset discovery. "
        "You receive dataset statistics and pre-computed findings. "
        "Generate a complete business intelligence report using actual numbers. "
        "Return JSON only."
    )

    def analyze(self, profile, column_roles, dataset_name, df=None):
        """Full autonomous analysis: compute stats -> AI interprets -> return insights."""
        findings = self._compute_findings(profile, column_roles, df)
        context = _build_rich_context(profile, column_roles, dataset_name, profile.get("quality", {}).get("total_rows", 0))
        findings_json = json.dumps(findings, default=str)[:2000]

        prompt = f"""{context}

Pre-computed statistical findings:
{findings_json}

Perform autonomous dataset analysis and return this JSON report:
{{
  "headline": "one sentence: most important finding with a specific number",
  "kpi_insights": [
    {{"kpi": "metric name", "value": "formatted value with units", "insight": "business meaning", "status": "good|warning|critical"}}
  ],
  "top_performers": [
    {{"category": "name", "metric": "what was measured", "value": "value", "insight": "why notable"}}
  ],
  "correlation_insights": [
    {{"columns": "col1 vs col2", "strength": "strong|moderate", "direction": "positive|negative", "business_meaning": "what this relationship means"}}
  ],
  "anomalies": [
    {{"finding": "description", "column": "column", "severity": "high|medium|low", "recommendation": "action"}}
  ],
  "trend_insights": [
    {{"trend": "description", "direction": "up|down|flat|volatile", "period": "time period if applicable"}}
  ],
  "data_quality_issues": ["issue 1", "issue 2"],
  "recommended_analyses": [
    {{"question": "suggested question to investigate", "why": "why this would be valuable"}}
  ],
  "overall_health": "excellent|good|fair|poor",
  "executive_summary": "3-4 sentences with key numbers summarizing the dataset"
}}"""

        raw = _ai_client.complete(self.SYSTEM, prompt, max_tokens=1500, json_mode=True)
        if raw:
            result = _parse_json(raw)
            if result:
                result["ai_available"] = True
                result["computed_findings"] = findings
                result["charts"] = self._build_auto_charts(profile, column_roles, df)
                return result

        return self._fallback_analysis(profile, column_roles, dataset_name, findings, df)

    def _compute_findings(self, profile, column_roles, df=None):
        findings = {"kpis": [], "top_categories": {}, "strong_correlations": [], "anomalies": [], "missing_summary": {}}
        quality = profile.get("quality", {})
        findings["missing_summary"] = {"total_missing_pct": quality.get("missing_values_pct", 0), "duplicate_rows": quality.get("duplicate_rows", 0), "quality_score": quality.get("quality_score", 0)}

        for col in profile.get("columns", []):
            if col.get("mean") is not None:
                findings["kpis"].append({"column": col["name"], "total": None, "mean": round(col["mean"], 2), "max": round(col.get("max_val", 0), 2), "min": round(col.get("min_val", 0), 2)})
                if col.get("skewness") and abs(col["skewness"]) > 2:
                    findings["anomalies"].append({"type": "skewed_distribution", "column": col["name"], "skewness": round(col["skewness"], 2), "severity": "high" if abs(col["skewness"]) > 4 else "medium"})
                if col.get("std") and col.get("mean") and col["mean"] != 0:
                    cv = col["std"] / abs(col["mean"])
                    if cv > 2:
                        findings["anomalies"].append({"type": "high_variance", "column": col["name"], "cv": round(cv, 2), "severity": "medium"})

        for col_name, miss_pct in quality.get("column_missing_pct", {}).items():
            if miss_pct > 20:
                findings["anomalies"].append({"type": "excessive_nulls", "column": col_name, "missing_pct": round(miss_pct, 1), "severity": "high" if miss_pct > 50 else "medium"})

        corr = profile.get("correlation_matrix", {})
        seen: set = set()
        for a, row in corr.items():
            for b, v in row.items():
                pair = f"{min(a,b)}:{max(a,b)}"
                if a != b and pair not in seen and isinstance(v, (int, float)) and not math.isnan(float(v)) and abs(float(v)) > 0.5:
                    seen.add(pair)
                    findings["strong_correlations"].append({"col1": a, "col2": b, "r": round(float(v), 3), "strength": "strong" if abs(float(v)) > 0.7 else "moderate", "direction": "positive" if float(v) > 0 else "negative"})

        if df is not None:
            import pandas as pd
            rev_col = column_roles.get("revenue") or column_roles.get("sales")
            cat_col = column_roles.get("category") or column_roles.get("region")
            if rev_col and cat_col and rev_col in df.columns and cat_col in df.columns:
                try:
                    if pd.api.types.is_numeric_dtype(df[rev_col]):
                        top = df.groupby(cat_col)[rev_col].sum().nlargest(5)
                        findings["top_categories"] = {"by": cat_col, "metric": rev_col, "top": {str(k): round(float(v), 2) for k, v in top.items()}}
                        for kpi in findings["kpis"]:
                            if kpi["column"] == rev_col:
                                kpi["total"] = round(float(df[rev_col].sum()), 2)
                except Exception:
                    pass

        return findings

    def _build_auto_charts(self, profile, column_roles, df=None):
        from analytics.engine import safe_serialize, ChartDataBuilder
        import pandas as pd
        charts = []
        if df is None:
            return charts
        builder = ChartDataBuilder()
        COLORS = ["#6366f1","#f43f5e","#06b6d4","#10b981","#f59e0b","#8b5cf6","#ec4899","#14b8a6","#f97316","#84cc16"]
        try:
            rev_col = column_roles.get("revenue") or column_roles.get("sales")
            cat_col = column_roles.get("category") or column_roles.get("region") or column_roles.get("product")
            date_col = column_roles.get("date")
            numeric_cols = [c["name"] for c in profile.get("columns", []) if c.get("mean") is not None]

            if rev_col and cat_col and rev_col in df.columns and cat_col in df.columns:
                if pd.api.types.is_numeric_dtype(df[rev_col]):
                    grouped = df.groupby(cat_col)[rev_col].sum().nlargest(10)
                    charts.append({"id": "top_categories", "title": f"{rev_col} by {cat_col}", "chart": safe_serialize({"labels": [str(k) for k in grouped.index], "datasets": [{"label": rev_col, "data": grouped.round(2).tolist(), "backgroundColor": COLORS[:len(grouped)]}], "chart_type": "bar", "title": f"Top {cat_col} by {rev_col}"})})

            if rev_col and date_col and rev_col in df.columns and date_col in df.columns:
                try:
                    tmp = df.copy()
                    tmp[date_col] = pd.to_datetime(tmp[date_col], errors="coerce")
                    tmp = tmp.dropna(subset=[date_col])
                    tmp["_period"] = tmp[date_col].dt.to_period("M").astype(str)
                    trend = tmp.groupby("_period")[rev_col].sum().sort_index().tail(24)
                    charts.append({"id": "time_trend", "title": f"{rev_col} Trend", "chart": safe_serialize({"labels": trend.index.tolist(), "datasets": [{"label": rev_col, "data": trend.round(2).tolist(), "borderColor": "#6366f1", "backgroundColor": "rgba(99,102,241,0.1)", "fill": True, "tension": 0.4}], "chart_type": "line", "title": f"{rev_col} Monthly Trend"})})
                except Exception:
                    pass

            if numeric_cols:
                primary = rev_col if (rev_col and rev_col in numeric_cols) else numeric_cols[0]
                charts.append({"id": "distribution", "title": f"Distribution of {primary}", "chart": builder.histogram_chart(df, primary)})

            if len(numeric_cols) >= 3:
                charts.append({"id": "correlation", "title": "Correlation Matrix", "chart": builder.correlation_heatmap(df)})
        except Exception as e:
            logger.warning(f"Auto chart building failed: {e}")
        return charts

    def _fallback_analysis(self, profile, column_roles, dataset_name, findings, df=None):
        quality = profile.get("quality", {})
        numeric_cols = [c["name"] for c in profile.get("columns", []) if c.get("mean") is not None]
        kpi_insights = [{"kpi": k["column"].replace("_", " ").title(), "value": f"avg={k['mean']}, max={k['max']}", "insight": f"'{k['column']}' ranges from {k['min']} to {k['max']}", "status": "good"} for k in findings.get("kpis", [])[:4]]
        corr_insights = [{"columns": f"{c['col1']} vs {c['col2']}", "strength": c["strength"], "direction": c["direction"], "business_meaning": f"r={c['r']} — moves {'together' if c['direction'] == 'positive' else 'inversely'}"} for c in findings.get("strong_correlations", [])[:3]]
        anomaly_insights = [{"finding": f"{a['type'].replace('_', ' ').title()} in '{a['column']}'", "column": a["column"], "severity": a.get("severity", "medium"), "recommendation": "Investigate this column"} for a in findings.get("anomalies", [])[:4]]
        qs = quality.get("quality_score", 0)
        return {
            "headline": f"Dataset '{dataset_name}': {quality.get('total_rows', 0):,} rows, {len(numeric_cols)} numeric columns analyzed",
            "kpi_insights": kpi_insights, "top_performers": [], "correlation_insights": corr_insights,
            "anomalies": anomaly_insights, "trend_insights": [],
            "data_quality_issues": [f"{quality.get('missing_values_pct', 0):.1f}% missing values"] if quality.get("missing_values_pct", 0) > 0 else [],
            "recommended_analyses": [{"question": f"What is the distribution of {numeric_cols[0]}?", "why": "Understanding spread helps identify outliers"}] if numeric_cols else [],
            "overall_health": "excellent" if qs >= 90 else "good" if qs >= 75 else "fair" if qs >= 50 else "poor",
            "executive_summary": f"Dataset '{dataset_name}' has {quality.get('total_rows', 0):,} rows and {quality.get('total_columns', 0)} columns. Quality score: {qs}/100. Add GROQ_API_KEY for AI-powered insights.",
            "ai_available": False, "computed_findings": findings,
            "charts": self._build_auto_charts(profile, column_roles, df),
        }
