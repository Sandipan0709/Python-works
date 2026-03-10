"""
Analytics App - REST API Views
================================
All AI-powered and data analytics API endpoints.

Endpoints:
  GET  /api/v1/analytics/<id>/           → Full analytics result
  GET  /api/v1/analytics/<id>/charts/<name>/  → Specific chart data
  GET  /api/v1/analytics/<id>/kpis/      → KPI data
  POST /api/v1/analytics/ai-query/       → Ask a question about a dataset (Task 2)
  GET  /api/v1/analytics/<id>/report/    → AI executive report (Task 3)
  GET  /api/v1/analytics/<id>/forecast-explanation/ → Explain forecast (Task 4)
  GET  /api/v1/analytics/<id>/anomalies/ → Anomaly detection (Task 5)
  POST /api/v1/analytics/nl-query/       → Natural language analytics (Task 6)
  GET  /api/v1/analytics/<id>/chart-suggestions/ → Auto chart suggestions (Task 7)
  GET  /api/v1/analytics/<id>/recommendations/   → Business recommendations (Task 11)
  GET  /api/v1/analytics/<id>/health-score/      → Dataset health score (Task 11)
  GET  /api/v1/analytics/<id>/kpi-detection/     → Auto KPI detection (Task 11)
  GET  /api/v1/analytics/ai-status/     → AI availability check
"""

import logging
import time

from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.throttling import UserRateThrottle

from datasets.models import Dataset
from .models import AnalyticsResult
from .serializers import AnalyticsResultSerializer

logger = logging.getLogger("analytics")


# ─────────────────────────────────────────────────────────────────────────────
# Throttle Classes (Task 8 — Rate Limiting)
# ─────────────────────────────────────────────────────────────────────────────

class AIQueryThrottle(UserRateThrottle):
    """Rate limit for AI query endpoints: 30/hour per user."""
    scope = "ai_query"
    rate = "30/hour"


class AnalyticsThrottle(UserRateThrottle):
    """Rate limit for heavy analytics: 60/hour per user."""
    scope = "analytics"
    rate = "60/hour"


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _get_analytics_result(dataset_id, user):
    """Get the latest completed AnalyticsResult for a dataset."""
    dataset = get_object_or_404(Dataset, id=dataset_id, owner=user)
    result = AnalyticsResult.objects.filter(
        dataset=dataset,
        status=AnalyticsResult.Status.COMPLETED
    ).order_by("-created_at").first()
    return dataset, result


def _load_dataframe(dataset):
    """Load dataset file into a pandas DataFrame."""
    try:
        import pandas as pd
        from analytics.engine import DataProcessor
        processor = DataProcessor()
        return processor.load_file(dataset.file.path, dataset.file_type)
    except Exception as e:
        logger.warning(f"Could not load DataFrame for {dataset.id}: {e}")
        return None


# ─────────────────────────────────────────────────────────────────────────────
# Standard Analytics Endpoints (existing, cleaned up)
# ─────────────────────────────────────────────────────────────────────────────

class AnalyticsResultAPIView(generics.RetrieveAPIView):
    """GET /api/v1/analytics/<dataset_id>/ — Full analytics result."""
    serializer_class = AnalyticsResultSerializer
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AnalyticsThrottle]

    def get_object(self):
        dataset = get_object_or_404(
            Dataset, id=self.kwargs["dataset_id"], owner=self.request.user
        )
        return get_object_or_404(
            AnalyticsResult, dataset=dataset, status=AnalyticsResult.Status.COMPLETED
        )


class ChartDataAPIView(APIView):
    """GET /api/v1/analytics/<dataset_id>/charts/<chart_name>/ — Specific chart data."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, dataset_id, chart_name):
        dataset, result = _get_analytics_result(dataset_id, request.user)
        if not result:
            return Response({"error": "No completed analytics found"}, status=404)
        return Response(result.get_chart(chart_name))


class KPIDataAPIView(APIView):
    """GET /api/v1/analytics/<dataset_id>/kpis/ — Summary KPI data."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, dataset_id):
        dataset, result = _get_analytics_result(dataset_id, request.user)
        if not result:
            return Response({"error": "No completed analytics found"}, status=404)
        return Response(result.get_kpis())


# ─────────────────────────────────────────────────────────────────────────────
# Task 2 — AI Data Analyst (Chat With Data)
# ─────────────────────────────────────────────────────────────────────────────

class AIQueryView(APIView):
    """
    POST /api/v1/analytics/ai-query/

    Ask any natural language question about an uploaded dataset.

    Request body:
      {
        "dataset_id": "uuid",
        "question": "Why did revenue drop in March?",
        "execute": true   // optional: actually run the pandas query
      }

    Response:
      {
        "interpretation": "...",
        "answer_text": "...",
        "chart": {...},
        "follow_up_questions": [...],
        "ai_available": true
      }
    """
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIQueryThrottle]

    def post(self, request):
        dataset_id = request.data.get("dataset_id")
        question = request.data.get("question", "").strip()
        execute_query = request.data.get("execute", True)

        if not dataset_id:
            return Response({"error": "dataset_id is required"}, status=400)
        if not question:
            return Response({"error": "question is required"}, status=400)
        if len(question) > 500:
            return Response({"error": "question too long (max 500 characters)"}, status=400)

        # Rate limiting check
        from .services.ai_service import AIAnalyticsService
        svc = AIAnalyticsService()
        if not svc.check_rate_limit(request.user.id, limit=30):
            return Response(
                {"error": "Rate limit exceeded. Maximum 30 AI queries per hour."},
                status=429
            )

        dataset, result = _get_analytics_result(dataset_id, request.user)
        if not result:
            return Response(
                {"error": "No completed analytics found. Please run analytics on this dataset first."},
                status=404
            )

        start = time.time()
        df = _load_dataframe(dataset) if execute_query else None

        try:
            plan = svc.answer_question(
                question=question,
                analytics_result=result,
                df=df,
            )
        except Exception as e:
            logger.exception(f"AI query failed: {e}")
            return Response({"error": "AI query processing failed", "detail": str(e)}, status=500)

        elapsed = round(time.time() - start, 3)

        return Response({
            "question": question,
            "interpretation": plan.get("interpretation", ""),
            "answer_text": plan.get("answer_text", ""),
            "business_context": plan.get("business_context", ""),
            "chart": plan.get("execution", {}).get("chart", {}),
            "result_data": plan.get("execution", {}).get("data", {}),
            "result_type": plan.get("execution", {}).get("result_type", ""),
            "follow_up_questions": plan.get("follow_up_questions", []),
            "chart_suggestion": plan.get("chart_suggestion", "none"),
            "chart_title": plan.get("chart_title", ""),
            "ai_available": plan.get("ai_available", False),
            "processing_time_s": elapsed,
            "dataset_name": dataset.name,
        })


# ─────────────────────────────────────────────────────────────────────────────
# Task 3 — Auto Executive Report
# ─────────────────────────────────────────────────────────────────────────────

class AIReportView(APIView):
    """
    GET /api/v1/analytics/<dataset_id>/report/
    GET /api/v1/analytics/<dataset_id>/report/?refresh=true

    Returns the full AI executive report for a dataset.
    Pass ?refresh=true to force regeneration (bypasses cache).
    """
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIQueryThrottle]

    def get(self, request, dataset_id):
        force_refresh = request.query_params.get("refresh", "false").lower() == "true"
        dataset, result = _get_analytics_result(dataset_id, request.user)
        if not result:
            return Response({"error": "No completed analytics found"}, status=404)

        from .services.ai_service import AIAnalyticsService
        try:
            report = AIAnalyticsService().get_or_generate_report(
                result, force_refresh=force_refresh
            )
        except Exception as e:
            logger.exception(f"Report generation failed: {e}")
            return Response({"error": "Report generation failed", "detail": str(e)}, status=500)

        return Response({
            "dataset_id": str(dataset.id),
            "dataset_name": dataset.name,
            "report": report,
        })


# ─────────────────────────────────────────────────────────────────────────────
# Task 4 — Forecast Explanation
# ─────────────────────────────────────────────────────────────────────────────

class ForecastExplanationView(APIView):
    """
    POST /api/v1/analytics/<dataset_id>/forecast-explanation/

    Explain forecast results in plain business language.

    Request body:
      {
        "forecast_data": {
          "historical_labels": [...],
          "historical_values": [...],
          "forecast_values": [...],
          "forecast_labels": [...]
        },
        "metric_name": "Revenue"
      }
    """
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIQueryThrottle]

    def post(self, request, dataset_id):
        dataset, result = _get_analytics_result(dataset_id, request.user)
        if not result:
            return Response({"error": "No completed analytics found"}, status=404)

        forecast_data = request.data.get("forecast_data", {})
        metric_name = request.data.get("metric_name", "Revenue")

        if not forecast_data:
            return Response({"error": "forecast_data is required"}, status=400)

        from .services.ai_service import AIAnalyticsService
        try:
            explanation = AIAnalyticsService().explain_forecast_result(
                forecast_data=forecast_data,
                metric_name=metric_name,
            )
        except Exception as e:
            logger.exception(f"Forecast explanation failed: {e}")
            return Response({"error": "Forecast explanation failed", "detail": str(e)}, status=500)

        return Response({
            "metric_name": metric_name,
            "explanation": explanation,
            "ai_available": explanation.get("ai_available", False),
        })


# ─────────────────────────────────────────────────────────────────────────────
# Task 5 — Smart Anomaly Detection
# ─────────────────────────────────────────────────────────────────────────────

class AnomalyDetectionView(APIView):
    """
    GET /api/v1/analytics/<dataset_id>/anomalies/

    Detect statistical anomalies and get AI-powered explanations.
    """
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AnalyticsThrottle]

    def get(self, request, dataset_id):
        dataset, result = _get_analytics_result(dataset_id, request.user)
        if not result:
            return Response({"error": "No completed analytics found"}, status=404)

        from .services.anomaly_service import AnomalyService
        try:
            anomaly_report = AnomalyService().analyze(result)
        except Exception as e:
            logger.exception(f"Anomaly detection failed: {e}")
            return Response({"error": "Anomaly detection failed", "detail": str(e)}, status=500)

        return Response({
            "dataset_id": str(dataset.id),
            "dataset_name": dataset.name,
            **anomaly_report,
        })


# ─────────────────────────────────────────────────────────────────────────────
# Task 6 — Natural Language Analytics
# ─────────────────────────────────────────────────────────────────────────────

class NaturalLanguageQueryView(APIView):
    """
    POST /api/v1/analytics/nl-query/

    Convert natural language commands to analytics queries and execute them.

    Example:
      "Show revenue growth for last 6 months"
      "Which product category is declining?"
    """
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIQueryThrottle]

    def post(self, request):
        dataset_id = request.data.get("dataset_id")
        query = request.data.get("query", "").strip()
        execute = request.data.get("execute", True)

        if not dataset_id or not query:
            return Response({"error": "dataset_id and query are required"}, status=400)

        dataset, result = _get_analytics_result(dataset_id, request.user)
        if not result:
            return Response({"error": "No completed analytics found"}, status=404)

        from .services.ai_service import AIAnalyticsService
        svc = AIAnalyticsService()

        if not svc.check_rate_limit(request.user.id, limit=30):
            return Response({"error": "Rate limit exceeded"}, status=429)

        df = _load_dataframe(dataset) if execute else None
        plan = svc.answer_question(question=query, analytics_result=result, df=df)

        return Response({
            "query": query,
            "interpretation": plan.get("interpretation", ""),
            "answer": plan.get("answer_text", ""),
            "business_context": plan.get("business_context", ""),
            "visualization": plan.get("execution", {}).get("chart", {}),
            "data": plan.get("execution", {}).get("data", {}),
            "chart_type": plan.get("chart_suggestion", "none"),
            "follow_ups": plan.get("follow_up_questions", []),
            "ai_available": plan.get("ai_available", False),
        })


# ─────────────────────────────────────────────────────────────────────────────
# Task 7 — Auto Chart Generator
# ─────────────────────────────────────────────────────────────────────────────

class ChartSuggestionsView(APIView):
    """
    GET /api/v1/analytics/<dataset_id>/chart-suggestions/

    Get AI-suggested chart configurations for the dataset dashboard.
    """
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AnalyticsThrottle]

    def get(self, request, dataset_id):
        dataset, result = _get_analytics_result(dataset_id, request.user)
        if not result:
            return Response({"error": "No completed analytics found"}, status=404)

        from .services.ai_service import AIAnalyticsService
        suggestions = AIAnalyticsService().get_chart_suggestions(result)

        return Response({
            "dataset_id": str(dataset.id),
            "dataset_name": dataset.name,
            **suggestions,
        })


# ─────────────────────────────────────────────────────────────────────────────
# Task 11 — Premium AI Features
# ─────────────────────────────────────────────────────────────────────────────

class BusinessRecommendationsView(APIView):
    """
    GET /api/v1/analytics/<dataset_id>/recommendations/

    Get AI-generated business recommendations based on dataset analysis.
    Example: "Increase marketing in Region A to boost sales."
    """
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIQueryThrottle]

    def get(self, request, dataset_id):
        dataset, result = _get_analytics_result(dataset_id, request.user)
        if not result:
            return Response({"error": "No completed analytics found"}, status=404)

        from .services.ai_service import AIAnalyticsService
        recommendations = AIAnalyticsService().get_recommendations(result)

        return Response({
            "dataset_id": str(dataset.id),
            "dataset_name": dataset.name,
            **recommendations,
        })


class DatasetHealthScoreView(APIView):
    """
    GET /api/v1/analytics/<dataset_id>/health-score/

    Get a multi-dimensional dataset health score (0-100) with grade and breakdown.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, dataset_id):
        dataset, result = _get_analytics_result(dataset_id, request.user)
        if not result:
            return Response({"error": "No completed analytics found"}, status=404)

        from .services.ai_service import AIAnalyticsService
        health = AIAnalyticsService().get_health_score(result)

        return Response({
            "dataset_id": str(dataset.id),
            "dataset_name": dataset.name,
            **health,
        })


class KPIDetectionView(APIView):
    """
    GET /api/v1/analytics/<dataset_id>/kpi-detection/

    Automatically identify important business metrics (KPIs) in the dataset.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, dataset_id):
        dataset, result = _get_analytics_result(dataset_id, request.user)
        if not result:
            return Response({"error": "No completed analytics found"}, status=404)

        from .services.kpi_service import KPIService
        svc = KPIService()
        kpis = svc.get_kpis_with_values(result)
        summary = svc.compute_summary_kpis(result)

        return Response({
            "dataset_id": str(dataset.id),
            "dataset_name": dataset.name,
            "detected_kpis": kpis,
            "summary": summary,
        })


class ExecutiveReportView(APIView):
    """
    GET /api/v1/analytics/<dataset_id>/executive-report/

    Full unified executive report combining all AI analysis components.
    """
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIQueryThrottle]

    def get(self, request, dataset_id):
        dataset, result = _get_analytics_result(dataset_id, request.user)
        if not result:
            return Response({"error": "No completed analytics found"}, status=404)

        from .services.report_service import ReportService
        try:
            report = ReportService().build_executive_report(result)
        except Exception as e:
            logger.exception(f"Executive report failed: {e}")
            return Response({"error": "Report generation failed", "detail": str(e)}, status=500)

        return Response(report)


# ─────────────────────────────────────────────────────────────────────────────
# AI Status Check
# ─────────────────────────────────────────────────────────────────────────────

class AIStatusView(APIView):
    """
    GET /api/v1/analytics/ai-status/

    Check if AI features are available (API key configured, service healthy).
    Useful for frontend to show/hide AI-powered UI elements.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        from analytics.ai_engine import _ai_client, AI_MODEL
        from analytics.models import AIRequestLog
        from django.conf import settings

        api_key_set = bool(getattr(settings, "GROQ_API_KEY", None))
        is_available = _ai_client.is_available

        # Recent usage stats (last 24h)
        from django.utils import timezone
        from datetime import timedelta
        since = timezone.now() - timedelta(hours=24)
        recent_calls = AIRequestLog.objects.filter(created_at__gte=since)
        total_24h = recent_calls.count()
        success_24h = recent_calls.filter(success=True).count()

        return Response({
            "ai_available": is_available,
            "api_key_configured": api_key_set,
            "model": AI_MODEL,
            "usage_last_24h": {
                "total_calls": total_24h,
                "successful_calls": success_24h,
                "success_rate_pct": round(success_24h / total_24h * 100, 1) if total_24h else 0,
            },
            "features": {
                "executive_report": is_available,
                "natural_language_query": is_available,
                "anomaly_explanation": is_available,
                "forecast_explanation": is_available,
                "business_recommendations": is_available,
                "chart_suggestions": is_available,
                "rule_based_fallback": True,  # Always available
            },
        })


# ─────────────────────────────────────────────────────────────────────────────
# Copilot — Multi-turn Conversational Query
# ─────────────────────────────────────────────────────────────────────────────

class CopilotQueryView(APIView):
    """
    POST /api/v1/analytics/<dataset_id>/copilot/

    Multi-turn conversational analysis. Maintains per-session chat history
    so follow-up questions work naturally ("and what about Q2?").

    Body:
        {"question": "...", "session_id": "optional-uuid"}
    """
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIQueryThrottle]

    def post(self, request, dataset_id):
        dataset, result = _get_analytics_result(dataset_id, request.user)
        if not result:
            return Response({"error": "Run analytics on this dataset first."}, status=400)

        body = request.data
        question = body.get("question", "").strip()
        session_id = body.get("session_id") or f"{request.user.id}:{dataset_id}"

        if not question:
            return Response({"error": "question is required"}, status=400)
        if len(question) > 500:
            return Response({"error": "Question too long (max 500 chars)"}, status=400)

        from .ai_copilot import AICopilot
        copilot = AICopilot(session_id=session_id)

        df = _load_dataframe(dataset)
        response_data = copilot.chat(
            question=question,
            profile=result.profile_data,
            column_roles=result.column_roles,
            dataset_name=dataset.name,
            df=df,
        )

        return Response({
            "session_id": session_id,
            "question": question,
            "answer": response_data.get("answer_text", ""),
            "chart": response_data.get("chart", {}),
            "follow_up_questions": response_data.get("follow_up_questions", []),
            "business_context": response_data.get("business_context", ""),
            "history_length": len(copilot.get_history()),
            "ai_available": response_data.get("ai_available", False),
        })

    def delete(self, request, dataset_id):
        """Clear copilot session history."""
        session_id = request.query_params.get("session_id") or f"{request.user.id}:{dataset_id}"
        from .ai_copilot import AICopilot
        AICopilot(session_id=session_id).clear_history()
        return Response({"cleared": True, "session_id": session_id})


# ─────────────────────────────────────────────────────────────────────────────
# Scenario Simulator — What-if Analysis
# ─────────────────────────────────────────────────────────────────────────────

class ScenarioSimulatorView(APIView):
    """
    POST /api/v1/analytics/<dataset_id>/scenario/

    Run a what-if scenario analysis.

    Body:
        {"scenario": "What if marketing spend increases 20%?"}
    """
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIQueryThrottle]

    def post(self, request, dataset_id):
        dataset, result = _get_analytics_result(dataset_id, request.user)
        if not result:
            return Response({"error": "Run analytics on this dataset first."}, status=400)

        scenario = request.data.get("scenario", "").strip()
        if not scenario:
            return Response({"error": "scenario description is required"}, status=400)

        from .scenario_simulator import ScenarioSimulator
        df = _load_dataframe(dataset)
        sim_result = ScenarioSimulator().simulate(
            scenario=scenario,
            profile=result.profile_data,
            column_roles=result.column_roles,
            dataset_name=dataset.name,
            df=df,
        )

        return Response({
            "dataset_id": str(dataset.id),
            "dataset_name": dataset.name,
            **sim_result,
        })


# ─────────────────────────────────────────────────────────────────────────────
# Narrative Report Generator
# ─────────────────────────────────────────────────────────────────────────────

class NarrativeReportView(APIView):
    """
    GET /api/v1/analytics/<dataset_id>/narrative/

    Generate a polished executive narrative report for the dataset.
    Suitable for sharing with stakeholders or exporting as a document.
    """
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIQueryThrottle]

    def get(self, request, dataset_id):
        dataset, result = _get_analytics_result(dataset_id, request.user)
        if not result:
            return Response({"error": "No completed analytics found."}, status=404)

        from .narrative_generator import NarrativeGenerator
        from .services.ai_service import AIAnalyticsService
        from .services.kpi_service import KPIService

        ai_report = result.ai_report or {}
        health_score = AIAnalyticsService().get_health_score(result)
        kpis = KPIService().get_kpis_with_values(result)

        report = NarrativeGenerator().generate_executive_report(
            profile=result.profile_data,
            column_roles=result.column_roles,
            dataset_name=dataset.name,
            row_count=dataset.row_count,
            ai_report=ai_report,
            health_score=health_score,
            kpis=kpis,
        )

        return Response({
            "dataset_id": str(dataset.id),
            **report,
        })


# ─────────────────────────────────────────────────────────────────────────────
# Strategy Advisor
# ─────────────────────────────────────────────────────────────────────────────

class StrategyAdvisorView(APIView):
    """
    GET  /api/v1/analytics/<dataset_id>/strategy/
         Full strategic action plan.

    POST /api/v1/analytics/<dataset_id>/strategy/
         Focused recommendations for a specific area.
         Body: {"focus_area": "revenue growth"}
    """
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIQueryThrottle]

    def get(self, request, dataset_id):
        dataset, result = _get_analytics_result(dataset_id, request.user)
        if not result:
            return Response({"error": "No completed analytics found."}, status=404)

        from .strategy_advisor import StrategyAdvisor
        from .services.ai_service import AIAnalyticsService
        from .services.anomaly_service import AnomalyService
        from .services.kpi_service import KPIService

        ai_report = result.ai_report or {}
        anomalies = AnomalyService().analyze(result)
        kpis = KPIService().get_kpis_with_values(result)

        advice = StrategyAdvisor().advise(
            profile=result.profile_data,
            column_roles=result.column_roles,
            dataset_name=dataset.name,
            row_count=dataset.row_count,
            ai_report=ai_report,
            anomalies=anomalies,
            kpis=kpis,
        )

        return Response({"dataset_id": str(dataset.id), "dataset_name": dataset.name, **advice})

    def post(self, request, dataset_id):
        dataset, result = _get_analytics_result(dataset_id, request.user)
        if not result:
            return Response({"error": "No completed analytics found."}, status=404)

        focus_area = request.data.get("focus_area", "").strip()
        if not focus_area:
            return Response({"error": "focus_area is required"}, status=400)

        from .strategy_advisor import StrategyAdvisor
        advice = StrategyAdvisor().get_focused_advice(
            focus_area=focus_area,
            profile=result.profile_data,
            column_roles=result.column_roles,
            dataset_name=dataset.name,
            ai_report=result.ai_report,
        )

        return Response({"dataset_id": str(dataset.id), "dataset_name": dataset.name, **advice})


# ─────────────────────────────────────────────────────────────────────────────
# Advanced Anomaly Explainer (Root Cause Analysis)
# ─────────────────────────────────────────────────────────────────────────────

class RootCauseView(APIView):
    """
    GET  /api/v1/analytics/<dataset_id>/root-cause/
         Batch root cause analysis for all detected anomalies.

    POST /api/v1/analytics/<dataset_id>/root-cause/
         Deep-dive on a single anomaly.
         Body: {"anomaly": {"column": "...", "type": "...", "description": "..."}}
    """
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AIQueryThrottle]

    def get(self, request, dataset_id):
        dataset, result = _get_analytics_result(dataset_id, request.user)
        if not result:
            return Response({"error": "No completed analytics found."}, status=404)

        from .anomaly_explainer import AnomalyExplainerAdvanced
        from .services.anomaly_service import AnomalyService

        anomaly_data = AnomalyService().analyze(result)
        anomalies = anomaly_data.get("anomalies", [])

        analysis = AnomalyExplainerAdvanced().batch_explain(
            anomalies=anomalies,
            profile=result.profile_data,
            column_roles=result.column_roles,
            dataset_name=dataset.name,
        )

        return Response({"dataset_id": str(dataset.id), "dataset_name": dataset.name, **analysis})

    def post(self, request, dataset_id):
        dataset, result = _get_analytics_result(dataset_id, request.user)
        if not result:
            return Response({"error": "No completed analytics found."}, status=404)

        anomaly = request.data.get("anomaly")
        if not anomaly:
            return Response({"error": "anomaly object is required"}, status=400)

        from .anomaly_explainer import AnomalyExplainerAdvanced
        df = _load_dataframe(dataset)
        analysis = AnomalyExplainerAdvanced().explain_anomaly(
            anomaly=anomaly,
            profile=result.profile_data,
            column_roles=result.column_roles,
            dataset_name=dataset.name,
            df=df,
        )

        return Response({"dataset_id": str(dataset.id), **analysis})


# ─────────────────────────────────────────────────────────────────────────────
# KPI Detector (Advanced)
# ─────────────────────────────────────────────────────────────────────────────

class AdvancedKPIView(APIView):
    """
    GET /api/v1/analytics/<dataset_id>/kpis-advanced/

    Enriched KPI detection with semantic matching, AI naming,
    trend signals, and formatted values.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, dataset_id):
        dataset, result = _get_analytics_result(dataset_id, request.user)
        if not result:
            return Response({"error": "No completed analytics found."}, status=404)

        from .kpi_detector import KPIDetector
        df = _load_dataframe(dataset)
        kpis = KPIDetector().detect(
            profile=result.profile_data,
            column_roles=result.column_roles,
            dataset_name=dataset.name,
            df=df,
            use_ai=True,
        )

        return Response({
            "dataset_id": str(dataset.id),
            "dataset_name": dataset.name,
            "kpis": kpis,
            "count": len(kpis),
        })
