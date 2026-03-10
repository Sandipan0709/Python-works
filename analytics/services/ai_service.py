"""
AI Analytics Service
=====================
Orchestrates all AI-powered analysis features.
This is the single entry point for AI functionality in the platform.

All heavy lifting is delegated to analytics/ai_engine.py.
This service layer handles:
  - Dataset loading (DataFrame retrieval)
  - Caching AI results
  - Rate limiting enforcement
  - Combining AI results with statistical data
"""

import logging
import time
from typing import Any, Dict, List, Optional

from django.core.cache import cache
from django.conf import settings

logger = logging.getLogger("analytics")

# Cache TTL constants
CACHE_TTL_REPORT = 60 * 60 * 4      # 4 hours for full reports
CACHE_TTL_QUERY  = 60 * 30          # 30 minutes for NL queries
CACHE_TTL_CHARTS = 60 * 60 * 2      # 2 hours for chart suggestions
CACHE_TTL_ANOMALY = 60 * 60 * 1     # 1 hour for anomaly results


class AIAnalyticsService:
    """
    High-level service for all AI analytics operations.
    Implements caching, error handling, and result enrichment.
    """

    # ── Dataset Insight Report ──────────────────────────────────────────────

    def get_or_generate_report(
        self,
        analytics_result,
        force_refresh: bool = False,
    ) -> Dict:
        """
        Get the AI executive report for an analytics result.
        Uses cache if available; regenerates on force_refresh or cache miss.

        Args:
            analytics_result: AnalyticsResult model instance
            force_refresh: Skip cache and regenerate

        Returns:
            AI report dict with executive_summary, key_findings, etc.
        """
        from analytics.ai_engine import generate_dataset_insights

        cache_key = f"ai_report:{analytics_result.id}"

        if not force_refresh:
            cached = cache.get(cache_key)
            if cached:
                logger.debug(f"AI report cache hit for {analytics_result.id}")
                return cached

        profile = analytics_result.profile_data
        column_roles = analytics_result.column_roles
        dataset = analytics_result.dataset

        start = time.time()
        report = generate_dataset_insights(
            profile=profile,
            column_roles=column_roles,
            dataset_name=dataset.name,
            row_count=dataset.row_count,
        )
        elapsed = round(time.time() - start, 2)
        report["generation_time_s"] = elapsed

        # Save to cache and persist to DB
        cache.set(cache_key, report, CACHE_TTL_REPORT)
        analytics_result.ai_report = report
        analytics_result.save(update_fields=["ai_report", "updated_at"])

        logger.info(f"AI report generated for dataset '{dataset.name}' in {elapsed}s")
        return report

    # ── Natural Language Query ──────────────────────────────────────────────

    def answer_question(
        self,
        question: str,
        analytics_result,
        df=None,
    ) -> Dict:
        """
        Answer a natural language question about the dataset.

        Args:
            question: User's question in plain English
            analytics_result: AnalyticsResult with profile data
            df: Optional DataFrame (if provided, executes the query against it)

        Returns:
            Dict with interpretation, answer_text, chart data, follow-up questions
        """
        from analytics.ai_engine import answer_data_question, NLQueryEngine

        profile = analytics_result.profile_data
        column_roles = analytics_result.column_roles
        dataset = analytics_result.dataset

        # Cache key includes normalized question
        cache_key = f"nlq:{analytics_result.dataset_id}:{hash(question.lower().strip())}"
        cached = cache.get(cache_key)
        if cached and df is None:
            return cached

        # Get AI interpretation plan
        plan = answer_data_question(
            question=question,
            profile=profile,
            column_roles=column_roles,
            dataset_name=dataset.name,
        )

        # Execute pandas operation if DataFrame provided
        if df is not None and plan.get("pandas_operation", {}).get("type") != "unsupported":
            engine = NLQueryEngine()
            execution_result = engine.execute_operation(plan, df)
            plan["execution"] = execution_result

        cache.set(cache_key, plan, CACHE_TTL_QUERY)
        return plan

    # ── Chart Suggestions ───────────────────────────────────────────────────

    def get_chart_suggestions(self, analytics_result) -> Dict:
        """Get AI-suggested chart configurations for the dataset."""
        from analytics.ai_engine import ChartSuggester

        cache_key = f"chart_suggestions:{analytics_result.id}"
        cached = cache.get(cache_key)
        if cached:
            return cached

        result = ChartSuggester().suggest(
            profile=analytics_result.profile_data,
            column_roles=analytics_result.column_roles,
            dataset_name=analytics_result.dataset.name,
        )
        cache.set(cache_key, result, CACHE_TTL_CHARTS)
        return result

    # ── Business Recommendations ────────────────────────────────────────────

    def get_recommendations(self, analytics_result) -> Dict:
        """Generate strategic business recommendations."""
        from analytics.ai_engine import RecommendationEngine

        cache_key = f"recommendations:{analytics_result.id}"
        cached = cache.get(cache_key)
        if cached:
            return cached

        result = RecommendationEngine().generate(
            profile=analytics_result.profile_data,
            column_roles=analytics_result.column_roles,
            ai_report=analytics_result.ai_report,
            dataset_name=analytics_result.dataset.name,
            row_count=analytics_result.dataset.row_count,
        )
        cache.set(cache_key, result, CACHE_TTL_REPORT)
        return result

    # ── Dataset Health Score ────────────────────────────────────────────────

    def get_health_score(self, analytics_result) -> Dict:
        """Compute multi-dimensional dataset health score."""
        from analytics.ai_engine import compute_dataset_health_score

        cache_key = f"health_score:{analytics_result.id}"
        cached = cache.get(cache_key)
        if cached:
            return cached

        result = compute_dataset_health_score(
            profile=analytics_result.profile_data,
            row_count=analytics_result.dataset.row_count,
        )
        cache.set(cache_key, result, CACHE_TTL_REPORT)
        return result

    # ── KPI Detection ───────────────────────────────────────────────────────

    def get_kpis(self, analytics_result) -> List[Dict]:
        """Auto-detect KPI columns in the dataset."""
        from analytics.ai_engine import detect_kpis

        cache_key = f"kpis:{analytics_result.id}"
        cached = cache.get(cache_key)
        if cached:
            return cached

        result = detect_kpis(
            profile=analytics_result.profile_data,
            column_roles=analytics_result.column_roles,
        )
        cache.set(cache_key, result, CACHE_TTL_REPORT)
        return result

    # ── Forecast Explanation ────────────────────────────────────────────────

    def explain_forecast_result(
        self,
        forecast_data: Dict,
        metric_name: str = "Revenue",
    ) -> Dict:
        """Explain a forecast result in plain business language."""
        from analytics.ai_engine import explain_forecast

        labels = forecast_data.get("historical_labels", [])
        actual = forecast_data.get("historical_values", [])
        forecast_vals = forecast_data.get("forecast_values", [])
        forecast_labels = forecast_data.get("forecast_labels", [])

        return explain_forecast(
            labels=labels,
            actual_values=actual,
            forecast_values=forecast_vals,
            forecast_labels=forecast_labels,
            metric_name=metric_name,
        )

    # ── Rate Limiting Helper ────────────────────────────────────────────────

    def check_rate_limit(self, user_id: int, limit: int = 20) -> bool:
        """
        Check if user has exceeded AI query rate limit.
        Returns True if allowed, False if rate limited.
        Default: 20 AI queries per hour per user.
        """
        cache_key = f"ai_rate_limit:{user_id}"
        current = cache.get(cache_key, 0)
        if current >= limit:
            return False
        cache.set(cache_key, current + 1, timeout=3600)  # 1 hour window
        return True
