"""Users App - Signals for post-save hooks."""
from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import User

@receiver(post_save, sender=User)
def set_default_quota(sender, instance, created, **kwargs):
    """Set dataset quota based on plan when user is created or plan changes."""
    if created:
        limits = instance.get_plan_limits()
        User.objects.filter(pk=instance.pk).update(
            datasets_quota=limits['datasets']
        )
