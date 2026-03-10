"""
Analytics App - Views
Full pipeline: run analytics, display results, AI reports, NL queries.
"""
import time
import logging
import json
import os
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.views.generic import DetailView, View
from django.contrib import messages
from django.http import JsonResponse

from datasets.models import Dataset
from .models import AnalyticsResult
from .engine import AnalyticsOrchestrator
from insights.models import Insight

logger = logging.getLogger('analytics')


class RunAnalyticsView(LoginRequiredMixin, View):
    def post(self, request, dataset_id):
        dataset = get_object_or_404(Dataset, id=dataset_id, owner=request.user)
        if AnalyticsResult.objects.filter(dataset=dataset, status=AnalyticsResult.Status.RUNNING).exists():
            messages.warning(request, 'Analytics already running.')
            return redirect('analytics:results', dataset_id=dataset_id)

        result = AnalyticsResult.objects.create(dataset=dataset, status=AnalyticsResult.Status.RUNNING)
        start = time.time()
        try:
            analysis = AnalyticsOrchestrator().run_full_analysis(dataset)
            elapsed = round(time.time() - start, 2)
            result.profile_data      = analysis.get('profile', {})
            result.cleaning_report   = analysis.get('cleaning_report', {})
            result.column_roles      = analysis.get('column_roles', {})
            result.chart_data        = analysis.get('charts', {})
            result.ai_report         = analysis.get('ai_report', {})
            result.processing_time_s = elapsed

            if analysis.get('status') == 'completed':
                result.status = AnalyticsResult.Status.COMPLETED
                Insight.objects.filter(dataset=dataset).delete()
                for ins in analysis.get('insights', []):
                    try:
                        Insight.objects.create(
                            dataset=dataset,
                            insight_type=ins.get('type', 'general'),
                            title=ins.get('title', '')[:255],
                            body=ins.get('body', ''),
                            value=ins.get('value'),
                            trend=ins.get('trend') or '',
                            color=ins.get('color', 'secondary'),
                            icon=ins.get('icon', 'info'),
                        )
                    except Exception as ie:
                        logger.warning(f"Insight save: {ie}")
                ai_ok = analysis.get('ai_report', {}).get('ai_available', False)
                ai_msg = " · AI analysis ✓" if ai_ok else ""
                messages.success(request, f'Analytics done in {elapsed}s — {len(analysis.get("insights",[]))} insights.{ai_msg}')
            else:
                result.status = AnalyticsResult.Status.FAILED
                result.error_message = '; '.join(analysis.get('errors', ['Unknown']))[:500]
                messages.error(request, f'Analytics failed: {result.error_message}')
        except Exception as e:
            logger.exception(f"Analytics crash {dataset_id}: {e}")
            result.status = AnalyticsResult.Status.FAILED
            result.error_message = str(e)[:500]
            messages.error(request, f'Error: {e}')
        finally:
            result.save()
        return redirect('analytics:results', dataset_id=dataset_id)


class AnalyticsResultsView(LoginRequiredMixin, DetailView):
    template_name = 'analytics/results.html'
    context_object_name = 'dataset'

    def get_object(self):
        return get_object_or_404(Dataset, id=self.kwargs['dataset_id'], owner=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        dataset = self.object
        result = AnalyticsResult.objects.filter(
            dataset=dataset, status=AnalyticsResult.Status.COMPLETED
        ).order_by('-created_at').first()

        ai_report = result.ai_report or {} if result else {}

        # Auto-upgrade: if stored report is rule-based but a key is now set, regenerate silently.
        if result and not ai_report.get('ai_available', False):
            from django.conf import settings as _settings
            from .ai_engine import _ai_client
            if getattr(_settings, 'GROQ_API_KEY', '') and _ai_client.is_available:
                try:
                    from .ai_engine import AIInsightEngine
                    fresh = AIInsightEngine().generate_full_report(
                        profile=result.profile_data or {},
                        column_roles=result.column_roles or {},
                        dataset_name=dataset.name,
                        row_count=dataset.row_count,
                    )
                    if fresh.get('ai_available'):
                        result.ai_report = fresh
                        result.save(update_fields=['ai_report'])
                        ai_report = fresh
                        logger.info(f"AI report auto-upgraded for '{dataset.name}'")
                except Exception as e:
                    logger.warning(f"Auto AI upgrade failed: {e}")

        from django.conf import settings as _s
        ai_key_set = bool(getattr(_s, 'GROQ_API_KEY', ''))

        context.update({
            'result': result,
            'insights': Insight.objects.filter(dataset=dataset).order_by('-priority') if result else Insight.objects.none(),
            'charts': result.chart_data or {} if result else {},
            'charts_json': json.dumps(result.chart_data or {}) if result else '{}',
            'kpis': result.get_kpis() if result else {},
            'profile': result.profile_data or {} if result else {},
            'cleaning_report': result.cleaning_report or {} if result else {},
            'column_roles': result.column_roles or {} if result else {},
            'ai_report': ai_report,
            'ai_key_configured': ai_key_set,
        })
        return context


class ChartDataAPIView(LoginRequiredMixin, View):
    def get(self, request, dataset_id, chart_name):
        dataset = get_object_or_404(Dataset, id=dataset_id, owner=request.user)
        result = AnalyticsResult.objects.filter(
            dataset=dataset, status=AnalyticsResult.Status.COMPLETED
        ).order_by('-created_at').first()
        if not result:
            return JsonResponse({'error': 'No results found'}, status=404)
        chart = result.get_chart(chart_name)
        if not chart:
            return JsonResponse({'error': f'Chart {chart_name} not found'}, status=404)
        return JsonResponse(chart)


class DataExplorerView(LoginRequiredMixin, View):
    """AJAX endpoint: generate chart for any column interactively."""
    def get(self, request, dataset_id):
        dataset = get_object_or_404(Dataset, id=dataset_id, owner=request.user)
        col = request.GET.get('column', '')
        chart_type = request.GET.get('chart_type', 'histogram')
        col2 = request.GET.get('column2', '')
        if not col:
            return JsonResponse({'error': 'column required'}, status=400)
        try:
            import pandas as pd
            from .engine import DataProcessor, ChartDataBuilder, safe_serialize
            fp = dataset.file.path
            ft = dataset.file_type or os.path.splitext(fp)[1].lstrip('.')
            proc = DataProcessor()
            df, _ = proc.clean(proc.load_file(fp, ft))
            if col not in df.columns:
                return JsonResponse({'error': f'Column not found: {col}'}, status=400)
            builder = ChartDataBuilder()
            chart = {}
            if chart_type == 'histogram':
                chart = builder.histogram_chart(df, col)
            elif chart_type == 'scatter' and col2 in df.columns:
                chart = builder.scatter_chart(df, col, col2)
            elif chart_type == 'bar':
                vc = df[col].value_counts().head(20)
                chart = safe_serialize({'labels': [str(l) for l in vc.index.tolist()],
                    'datasets': [{'label': col, 'data': vc.values.tolist(), 'backgroundColor': 'rgba(99,102,241,0.7)'}],
                    'chart_type': 'bar'})
            elif chart_type == 'pie':
                vc = df[col].value_counts().head(10)
                clrs = ['#6366f1','#f43f5e','#06b6d4','#10b981','#f59e0b','#8b5cf6','#ec4899','#14b8a6','#f97316','#84cc16']
                chart = safe_serialize({'labels': [str(l) for l in vc.index.tolist()],
                    'datasets': [{'data': vc.values.tolist(), 'backgroundColor': clrs[:len(vc)]}],
                    'chart_type': 'doughnut'})
            s = df[col]
            stats = {'dtype': str(s.dtype), 'null_pct': round(float(s.isna().mean()*100), 2),
                     'unique': int(s.nunique()), 'count': int(s.count())}
            if pd.api.types.is_numeric_dtype(s) and len(s.dropna()) > 0:
                stats.update({'mean': round(float(s.mean()), 4), 'std': round(float(s.std()), 4),
                              'min': round(float(s.min()), 4), 'max': round(float(s.max()), 4)})
            return JsonResponse({'chart': chart, 'stats': stats})
        except Exception as e:
            logger.exception(f"Explorer error: {e}")
            return JsonResponse({'error': str(e)}, status=500)


class NLQueryView(LoginRequiredMixin, View):
    """
    POST: Natural language question → 3-step AI analytics pipeline.

    Pipeline:
      1. Build rich dataset context
      2. AI generates structured JSON analysis plan
      3. Backend executes plan with pandas
      4. AI explains actual results with insights

    Body: {question: "Which region has the highest revenue?"}
    """
    def post(self, request, dataset_id):
        dataset = get_object_or_404(Dataset, id=dataset_id, owner=request.user)
        try:
            body = json.loads(request.body)
            question = body.get('question', '').strip()
        except (json.JSONDecodeError, Exception):
            question = request.POST.get('question', '').strip()

        if not question:
            return JsonResponse({'error': 'question is required'}, status=400)
        if len(question) > 500:
            return JsonResponse({'error': 'Question too long (max 500 chars)'}, status=400)

        result = AnalyticsResult.objects.filter(
            dataset=dataset, status=AnalyticsResult.Status.COMPLETED
        ).order_by('-created_at').first()

        if not result:
            return JsonResponse({'error': 'Run analytics on this dataset first'}, status=400)

        try:
            from .engine import DataProcessor
            from .ai_engine import NLQueryEngine

            # Load dataframe
            fp = dataset.file.path
            ft = dataset.file_type or os.path.splitext(fp)[1].lstrip('.')
            proc = DataProcessor()
            df, _ = proc.clean(proc.load_file(fp, ft))

            engine = NLQueryEngine()

            # Step 1+2: AI generates structured analysis plan
            plan = engine.query(
                question=question,
                profile=result.profile_data or {},
                column_roles=result.column_roles or {},
                dataset_name=dataset.name,
            )

            # Step 3+4: Execute + AI explains actual results
            plan = engine.execute_and_explain(plan, df, dataset_name=dataset.name)

            execution = plan.get('execution', {})
            return JsonResponse({
                'question': question,
                'interpretation': plan.get('interpretation', question),
                'answer_text': plan.get('answer_text', ''),
                'business_insight': plan.get('business_insight', ''),
                'trends': plan.get('trends', []),
                'anomalies_found': plan.get('anomalies_found', []),
                'result_type': execution.get('result_type', 'unknown'),
                'data': execution.get('data', {}),
                'chart': execution.get('chart', {}),
                'error': execution.get('error'),
                'follow_up_questions': plan.get('follow_up_questions', []),
                'ai_available': plan.get('ai_available', False),
                'explained_by_ai': plan.get('explained_by_ai', False),
            })

        except Exception as e:
            logger.exception(f"NL Query error for {dataset_id}: {e}")
            return JsonResponse({'error': str(e)}, status=500)


class AutonomousAnalysisView(LoginRequiredMixin, View):
    """
    POST: Autonomous AI analyst — automatically scan and discover insights.
    No question needed — AI scans the full dataset and returns:
    - KPI insights
    - Top performers
    - Correlations
    - Anomalies
    - Trends
    - Recommendations
    - Auto-generated charts
    """
    def post(self, request, dataset_id):
        dataset = get_object_or_404(Dataset, id=dataset_id, owner=request.user)

        result = AnalyticsResult.objects.filter(
            dataset=dataset, status=AnalyticsResult.Status.COMPLETED
        ).order_by('-created_at').first()

        if not result:
            return JsonResponse({'error': 'Run analytics on this dataset first'}, status=400)

        try:
            from .engine import DataProcessor
            from .ai_engine import AutonomousAnalystEngine

            # Load dataframe
            fp = dataset.file.path
            ft = dataset.file_type or os.path.splitext(fp)[1].lstrip('.')
            proc = DataProcessor()
            df, _ = proc.clean(proc.load_file(fp, ft))

            engine = AutonomousAnalystEngine()
            analysis = engine.analyze(
                profile=result.profile_data or {},
                column_roles=result.column_roles or {},
                dataset_name=dataset.name,
                df=df,
            )

            return JsonResponse(analysis)

        except Exception as e:
            logger.exception(f"Autonomous analysis error for {dataset_id}: {e}")
            return JsonResponse({'error': str(e)}, status=500)


class AIReportView(LoginRequiredMixin, View):
    """
    POST: Re-generate AI report for a dataset (useful if new API key added).
    GET:  Return current AI report as JSON.
    """
    def get(self, request, dataset_id):
        dataset = get_object_or_404(Dataset, id=dataset_id, owner=request.user)
        result = AnalyticsResult.objects.filter(
            dataset=dataset, status=AnalyticsResult.Status.COMPLETED
        ).order_by('-created_at').first()
        if not result:
            return JsonResponse({'error': 'No analytics results found'}, status=404)
        return JsonResponse(result.ai_report or {})

    def post(self, request, dataset_id):
        dataset = get_object_or_404(Dataset, id=dataset_id, owner=request.user)
        result = AnalyticsResult.objects.filter(
            dataset=dataset, status=AnalyticsResult.Status.COMPLETED
        ).order_by('-created_at').first()
        if not result:
            return JsonResponse({'error': 'Run analytics first'}, status=400)
        try:
            from .ai_engine import _ai_client, AIInsightEngine
            if not _ai_client.is_available:
                from django.conf import settings as _s
                key = getattr(_s, 'GROQ_API_KEY', '')
                if not key:
                    return JsonResponse({
                        'error': 'GROQ_API_KEY is not set in your .env file. '
                                 'Get a free key at https://console.groq.com'
                    }, status=400)
                return JsonResponse({
                    'error': 'Groq client failed to initialize. '
                             'Check that groq is installed: pip install groq'
                }, status=400)

            engine = AIInsightEngine()
            ai_report = engine.generate_full_report(
                profile=result.profile_data or {},
                column_roles=result.column_roles or {},
                dataset_name=dataset.name,
                row_count=dataset.row_count,
            )
            if not ai_report.get('ai_available'):
                return JsonResponse({
                    'error': 'AI call returned rule-based fallback. '
                             'Check server logs for the Groq error.'
                }, status=500)
            result.ai_report = ai_report
            result.save(update_fields=['ai_report'])
            return JsonResponse(ai_report)
        except Exception as e:
            logger.exception(f"AI report regeneration failed: {e}")
            return JsonResponse({'error': str(e)}, status=500)


class ForecastView(LoginRequiredMixin, View):
    """
    POST: Generate time series forecast for a dataset's revenue column.
    Body: {periods: 6}  (optional)
    """
    def post(self, request, dataset_id):
        dataset = get_object_or_404(Dataset, id=dataset_id, owner=request.user)
        result = AnalyticsResult.objects.filter(
            dataset=dataset, status=AnalyticsResult.Status.COMPLETED
        ).order_by('-created_at').first()

        if not result:
            return JsonResponse({'error': 'Run analytics first'}, status=400)

        try:
            body = json.loads(request.body) if request.body else {}
        except Exception:
            body = {}

        periods = max(3, min(24, int(body.get('periods', 6))))

        revenue_trend = result.chart_data.get('revenue_trend', {})
        if not revenue_trend or not revenue_trend.get('labels'):
            return JsonResponse({'error': 'No time series data available for this dataset'}, status=400)

        labels = revenue_trend['labels']
        datasets_data = revenue_trend.get('datasets', [])
        if not datasets_data:
            return JsonResponse({'error': 'No revenue data available'}, status=400)

        values = datasets_data[0].get('data', [])
        if len(values) < 3:
            return JsonResponse({'error': 'Need at least 3 time periods for forecasting'}, status=400)

        try:
            from .forecasting import TimeSeriesForecaster
            forecaster = TimeSeriesForecaster()
            forecast_chart = forecaster.forecast(labels, values, periods=periods)
            seasonality = forecaster.analyze_seasonality(values)

            if 'error' in forecast_chart:
                return JsonResponse({'error': forecast_chart['error']}, status=400)

            return JsonResponse({
                'chart': forecast_chart,
                'seasonality': seasonality,
                'periods_forecast': periods,
            })
        except Exception as e:
            logger.exception(f"Forecast error for {dataset_id}: {e}")
            return JsonResponse({'error': str(e)}, status=500)
