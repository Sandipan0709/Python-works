# Load Celery app when Django starts (optional — works without it)
try:
    from .celery import app as celery_app
    __all__ = ('celery_app',)
except ImportError:
    pass
