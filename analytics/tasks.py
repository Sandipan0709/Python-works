"""
Analytics Celery Tasks
=======================
Background task processing for AI-heavy operations.

All AI operations that may take 5-30 seconds are offloaded here
to keep API responses snappy and prevent request timeouts.

Tasks:
  run_analytics_for_dataset    → Full analytics pipeline (sync fallback available)
  generate_ai_report_async     → AI executive report generation
  detect_anomalies_async       → Background anomaly detection
  generate_recommendations_async → Business recommendation generation

Usage:
  # Async (with Celery running)
  run_analytics_for_dataset.delay(dataset_id=str(dataset.id), user_id=user.id)

  # Sync fallback (no Celery required)
  run_analytics_for_dataset_sync(dataset_id=str(dataset.id), user_id=user.id)
"""

import logging
import time
from typing import Optional

logger = logging.getLogger("analytics")


# ─────────────────────────────────────────────────────────────────────────────
# Celery Task Definitions
# Wrapped in try/except so the app works without Celery installed
# ─────────────────────────────────────────────────────────────────────────────

try:
    from celery import shared_task
    CELERY_AVAILABLE = True
except ImportError:
    CELERY_AVAILABLE = False
    # Create a no-op decorator so tasks can still be called synchronously
    def shared_task(*args, **kwargs):
        def decorator(func):
            func.delay = func  # .delay() just calls the function directly
            func.apply_async = lambda *a, **kw: func(*a, **kw)
            return func
        if len(args) == 1 and callable(args[0]):
            return decorator(args[0])
        return decorator


@shared_task(bind=True, max_retries=2, default_retry_delay=10)
def run_analytics_for_dataset(self, dataset_id: str, user_id: int):
    """
    Full analytics pipeline task.
    Runs: data profiling → AI report → anomaly detection → KPI extraction.
    
    This is the primary task called after dataset upload.
    """
    from datasets.models import Dataset
    from analytics.models import AnalyticsResult
    from analytics.engine import AnalyticsOrchestrator

    try:
        dataset = Dataset.objects.get(id=dataset_id, owner_id=user_id)
    except Dataset.DoesNotExist:
        logger.error(f"Dataset {dataset_id} not found for user {user_id}")
        return {"status": "error", "message": "Dataset not found"}

    # Skip if already running
    if AnalyticsResult.objects.filter(dataset=dataset, status=AnalyticsResult.Status.RUNNING).exists():
        logger.info(f"Analytics already running for dataset {dataset_id}")
        return {"status": "skipped", "message": "Already running"}

    result = AnalyticsResult.objects.create(
        dataset=dataset,
        status=AnalyticsResult.Status.RUNNING
    )
    start = time.time()

    try:
        orchestrator = AnalyticsOrchestrator()
        analysis = orchestrator.run_full_analysis(dataset)
        elapsed = round(time.time() - start, 2)

        result.profile_data = analysis.get("profile", {})
        result.cleaning_report = analysis.get("cleaning_report", {})
        result.column_roles = analysis.get("column_roles", {})
        result.chart_data = analysis.get("charts", {})
        result.ai_report = analysis.get("ai_report", {})
        result.processing_time_s = elapsed
        result.status = (
            AnalyticsResult.Status.COMPLETED
            if analysis.get("status") == "completed"
            else AnalyticsResult.Status.FAILED
        )
        result.save()

        logger.info(f"Analytics completed for dataset '{dataset.name}' in {elapsed}s")
        return {"status": "completed", "result_id": str(result.id), "elapsed_s": elapsed}

    except Exception as exc:
        result.status = AnalyticsResult.Status.FAILED
        result.error_message = str(exc)[:1000]
        result.save()
        logger.exception(f"Analytics failed for dataset {dataset_id}: {exc}")

        # Retry for transient errors
        if CELERY_AVAILABLE and self.request.retries < self.max_retries:
            raise self.retry(exc=exc)

        return {"status": "error", "message": str(exc)}


@shared_task
def generate_ai_report_async(analytics_result_id: str, force_refresh: bool = False):
    """
    Generate or refresh the AI executive report for an analytics result.
    Called automatically after analytics complete, or manually to refresh.
    """
    from analytics.models import AnalyticsResult
    from analytics.services.ai_service import AIAnalyticsService

    try:
        result = AnalyticsResult.objects.get(id=analytics_result_id)
        service = AIAnalyticsService()
        report = service.get_or_generate_report(result, force_refresh=force_refresh)
        logger.info(f"AI report generated for result {analytics_result_id}, ai_available={report.get('ai_available')}")
        return {"status": "completed", "ai_available": report.get("ai_available", False)}
    except Exception as exc:
        logger.exception(f"AI report generation failed for {analytics_result_id}: {exc}")
        return {"status": "error", "message": str(exc)}


@shared_task
def detect_anomalies_async(analytics_result_id: str):
    """Detect anomalies for an analytics result in the background."""
    from analytics.models import AnalyticsResult
    from analytics.services.anomaly_service import AnomalyService

    try:
        result = AnalyticsResult.objects.get(id=analytics_result_id)
        service = AnomalyService()
        anomalies = service.analyze(result)
        count = len(anomalies.get("anomalies", []))
        severity = anomalies.get("overall_severity", "none")
        logger.info(f"Anomaly detection complete: {count} anomalies, severity={severity}")
        return {"status": "completed", "anomaly_count": count, "severity": severity}
    except Exception as exc:
        logger.exception(f"Anomaly detection failed for {analytics_result_id}: {exc}")
        return {"status": "error", "message": str(exc)}


@shared_task
def generate_recommendations_async(analytics_result_id: str):
    """Generate business recommendations in the background."""
    from analytics.models import AnalyticsResult
    from analytics.services.ai_service import AIAnalyticsService

    try:
        result = AnalyticsResult.objects.get(id=analytics_result_id)
        service = AIAnalyticsService()
        recs = service.get_recommendations(result)
        count = len(recs.get("recommendations", []))
        logger.info(f"Recommendations generated: {count} items for result {analytics_result_id}")
        return {"status": "completed", "recommendation_count": count}
    except Exception as exc:
        logger.exception(f"Recommendations failed for {analytics_result_id}: {exc}")
        return {"status": "error", "message": str(exc)}


# ─────────────────────────────────────────────────────────────────────────────
# Synchronous fallback (for use without Celery)
# ─────────────────────────────────────────────────────────────────────────────

def run_analytics_for_dataset_sync(dataset_id: str, user_id: int) -> dict:
    """
    Synchronous version of run_analytics_for_dataset.
    Used when Celery is not configured (development / simple deployment).
    """
    return run_analytics_for_dataset(dataset_id=dataset_id, user_id=user_id)
