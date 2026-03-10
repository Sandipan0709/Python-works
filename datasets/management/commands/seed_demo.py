"""
Management Command: seed_demo
==============================
Loads sample data and creates a demo user + demo dataset
so the app is immediately usable after first install.

Usage:
    python manage.py seed_demo
    python manage.py seed_demo --email admin@demo.com --password demo1234
"""

import os
import shutil
import logging
import time
from pathlib import Path

from django.core.management.base import BaseCommand
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger('analytics')

DEMO_EMAIL    = "demo@datapulse.io"
DEMO_PASSWORD = "Demo@12345"
ADMIN_EMAIL   = "admin@datapulse.io"
ADMIN_PASSWORD = "Admin@12345"

# Resolve to project root (3 levels up from this file)
_PROJ_ROOT = Path(__file__).resolve().parents[3]
SAMPLE_CSV = _PROJ_ROOT / 'sample_data' / 'ecommerce_sales_2023.csv'


class Command(BaseCommand):
    help = 'Seeds the database with a demo user and sample dataset for testing.'

    def add_arguments(self, parser):
        parser.add_argument('--email',    default=DEMO_EMAIL,    help='Demo user email')
        parser.add_argument('--password', default=DEMO_PASSWORD, help='Demo user password')
        parser.add_argument('--skip-analytics', action='store_true', help='Skip running analytics engine')

    def handle(self, *args, **options):
        self.stdout.write(self.style.MIGRATE_HEADING('\n🚀  DataPulse — Demo Seed\n'))

        # ── 1. Create admin superuser ──────────────────────────────────────
        self._create_superuser()

        # ── 2. Create demo user ────────────────────────────────────────────
        demo_user = self._create_demo_user(options['email'], options['password'])

        # ── 3. Upload sample dataset ───────────────────────────────────────
        if not SAMPLE_CSV.exists():
            self.stdout.write(self.style.WARNING(f'  ⚠  Sample CSV not found at: {SAMPLE_CSV}'))
            self.stdout.write('     Run: python sample_data/generate.py to create it.')
            return

        dataset = self._create_dataset(demo_user)

        # ── 4. Run analytics ───────────────────────────────────────────────
        if not options['skip_analytics']:
            self._run_analytics(dataset)

        # ── Summary ───────────────────────────────────────────────────────
        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS('✅  Demo seed complete!\n'))
        self.stdout.write(f'   Demo user:  {options["email"]}')
        self.stdout.write(f'   Password:   {options["password"]}')
        self.stdout.write(f'   Admin user: {ADMIN_EMAIL}')
        self.stdout.write(f'   Admin pass: {ADMIN_PASSWORD}')
        self.stdout.write('')
        self.stdout.write('   → Open http://localhost:8000/ and log in\n')

    # ─────────────────────────────────────────────────────────────────────────

    def _create_superuser(self):
        from users.models import User
        if User.objects.filter(email=ADMIN_EMAIL).exists():
            self.stdout.write(f'  ℹ  Admin already exists: {ADMIN_EMAIL}')
            return
        User.objects.create_superuser(
            username='admin',
            email=ADMIN_EMAIL,
            password=ADMIN_PASSWORD,
            first_name='Admin',
            last_name='User',
        )
        self.stdout.write(self.style.SUCCESS(f'  ✓  Created superuser: {ADMIN_EMAIL}'))

    def _create_demo_user(self, email, password):
        from users.models import User
        if User.objects.filter(email=email).exists():
            user = User.objects.get(email=email)
            self.stdout.write(f'  ℹ  Demo user already exists: {email}')
            return user

        user = User.objects.create_user(
            username=email.split('@')[0],
            email=email,
            password=password,
            first_name='Alex',
            last_name='Demo',
            company='DataPulse Inc.',
            job_title='Data Analyst',
            plan='pro',
            datasets_quota=100,
            onboarding_completed=True,
            email_verified=True,
        )
        self.stdout.write(self.style.SUCCESS(f'  ✓  Created demo user: {email}'))
        return user

    def _create_dataset(self, owner):
        from datasets.models import Dataset
        import uuid

        # Check if demo dataset already exists
        existing = Dataset.objects.filter(owner=owner, name='E-Commerce Sales 2023').first()
        if existing:
            self.stdout.write(f'  ℹ  Demo dataset already exists')
            return existing

        # Copy sample CSV to media directory
        dest_dir = Path(settings.MEDIA_ROOT) / 'datasets' / str(owner.id)
        dest_dir.mkdir(parents=True, exist_ok=True)
        file_id = uuid.uuid4().hex
        dest_file = dest_dir / f'{file_id}.csv'
        shutil.copy2(SAMPLE_CSV, dest_file)

        # Relative path for the FileField
        relative_path = f'datasets/{owner.id}/{file_id}.csv'
        file_size = dest_file.stat().st_size

        dataset = Dataset.objects.create(
            owner=owner,
            name='E-Commerce Sales 2023',
            description=(
                'Sample e-commerce dataset with 1,818 orders across 7 product categories, '
                '5 regions, and 200 customers. Includes intentional missing values and '
                'duplicates for demonstration purposes.'
            ),
            file=relative_path,
            original_filename='ecommerce_sales_2023.csv',
            file_type=Dataset.FileType.CSV,
            file_size=file_size,
            status=Dataset.Status.PENDING,
        )
        self.stdout.write(self.style.SUCCESS(f'  ✓  Created demo dataset: {dataset.name}'))
        return dataset

    def _run_analytics(self, dataset):
        from analytics.engine import AnalyticsOrchestrator
        from analytics.models import AnalyticsResult
        from insights.models import Insight
        import time as t

        self.stdout.write('  ⚙  Running analytics engine...')
        start = t.time()

        result = AnalyticsResult.objects.create(
            dataset=dataset,
            status=AnalyticsResult.Status.RUNNING,
        )

        try:
            orchestrator = AnalyticsOrchestrator()
            analysis = orchestrator.run_full_analysis(dataset)
            elapsed = t.time() - start

            result.profile_data    = analysis.get('profile', {})
            result.cleaning_report = analysis.get('cleaning_report', {})
            result.column_roles    = analysis.get('column_roles', {})
            result.chart_data      = analysis.get('charts', {})
            result.processing_time_s = round(elapsed, 2)

            if analysis['status'] == 'completed':
                result.status = AnalyticsResult.Status.COMPLETED
                quality = analysis['profile'].get('quality', {})
                dataset.status = dataset.Status.READY
                dataset.missing_values_count = quality.get('missing_values_total', 0)
                dataset.duplicate_rows_count = quality.get('duplicate_rows', 0)
                dataset.data_quality_score   = quality.get('quality_score', 0)
                dataset.columns_metadata     = {'columns': analysis['profile'].get('columns', [])}
                dataset.save()

                Insight.objects.filter(dataset=dataset).delete()
                for ins_data in analysis.get('insights', []):
                    Insight.objects.create(
                        dataset=dataset,
                        insight_type=ins_data.get('type', 'general'),
                        title=ins_data.get('title', ''),
                        body=ins_data.get('body', ''),
                        value=ins_data.get('value'),
                        trend=ins_data.get('trend') or '',
                        color=ins_data.get('color', 'secondary'),
                        icon=ins_data.get('icon', 'info'),
                    )

                n_insights = len(analysis.get('insights', []))
                self.stdout.write(self.style.SUCCESS(
                    f'  ✓  Analytics complete in {elapsed:.1f}s — {n_insights} insights generated'
                ))
            else:
                result.status = AnalyticsResult.Status.FAILED
                result.error_message = '; '.join(analysis.get('errors', []))
                self.stdout.write(self.style.ERROR(f'  ✗  Analytics failed: {result.error_message}'))

        except Exception as e:
            result.status = AnalyticsResult.Status.FAILED
            result.error_message = str(e)
            self.stdout.write(self.style.ERROR(f'  ✗  Analytics crashed: {e}'))

        finally:
            result.save()
