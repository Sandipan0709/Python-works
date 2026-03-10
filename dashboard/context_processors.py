"""Dashboard context processor — injects global context into all templates."""
from datasets.models import Dataset

def dashboard_context(request):
    if not request.user.is_authenticated:
        return {}
    return {
        'user_datasets_count': Dataset.objects.filter(owner=request.user).count(),
        'user_plan': request.user.plan,
        'user_can_upload': request.user.can_upload_dataset,
    }
