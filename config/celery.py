"""
Celery Application Configuration
==================================
Background task processing for AI-heavy operations.

Setup (optional — app works without Celery):
  1. Install Redis: brew install redis / apt-get install redis-server
  2. Add REDIS_URL=redis://localhost:6379/0 to your .env
  3. Install deps: pip install celery redis django-redis
  4. Start worker: celery -A config worker -l info
  5. Monitor tasks: celery -A config flower

Without Celery, all tasks run synchronously and the app works normally.
"""

import os
from celery import Celery

# Set the default Django settings module
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

app = Celery('datapulse')

# Load config from Django settings (CELERY_* namespace)
app.config_from_object('django.conf:settings', namespace='CELERY')

# Auto-discover tasks in all installed apps
app.autodiscover_tasks()


@app.task(bind=True, ignore_result=True)
def debug_task(self):
    """Health check task."""
    print(f'Celery worker running | Request: {self.request!r}')
