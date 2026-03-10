"""
Users App - Models
Custom User model extending AbstractUser with SaaS-specific fields.
"""

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _


class User(AbstractUser):
    """
    Extended User model with profile and subscription fields.
    Using email as the primary identifier instead of username.
    """

    class Plan(models.TextChoices):
        FREE = 'free', _('Free')
        STARTER = 'starter', _('Starter')
        PRO = 'pro', _('Pro')
        ENTERPRISE = 'enterprise', _('Enterprise')

    # Override email to make it unique and required
    email = models.EmailField(_('email address'), unique=True)

    # Profile fields
    company = models.CharField(max_length=150, blank=True)
    job_title = models.CharField(max_length=100, blank=True)
    avatar = models.ImageField(upload_to='avatars/', null=True, blank=True)
    bio = models.TextField(max_length=500, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    timezone = models.CharField(max_length=50, default='UTC')

    # SaaS subscription fields
    plan = models.CharField(max_length=20, choices=Plan.choices, default=Plan.FREE)
    datasets_quota = models.IntegerField(default=5)      # Max datasets allowed
    api_calls_today = models.IntegerField(default=0)
    total_storage_mb = models.FloatField(default=0.0)    # Used storage in MB

    # Metadata
    email_verified = models.BooleanField(default=False)
    onboarding_completed = models.BooleanField(default=False)
    last_active = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username', 'first_name', 'last_name']

    class Meta:
        verbose_name = _('User')
        verbose_name_plural = _('Users')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.get_full_name()} <{self.email}>"

    @property
    def full_name(self):
        return self.get_full_name() or self.username

    @property
    def datasets_count(self):
        """Return number of datasets owned by user."""
        return self.datasets.count()

    @property
    def storage_used_mb(self):
        """Calculate total storage used across all datasets."""
        return sum(
            d.file_size_mb for d in self.datasets.all()
        )

    @property
    def can_upload_dataset(self):
        """Check if user has remaining dataset quota."""
        return self.datasets_count < self.datasets_quota

    def get_plan_limits(self):
        """Return plan-specific limits."""
        limits = {
            'free':       {'datasets': 5,    'storage_mb': 100,   'api_calls': 100},
            'starter':    {'datasets': 25,   'storage_mb': 1000,  'api_calls': 1000},
            'pro':        {'datasets': 100,  'storage_mb': 10000, 'api_calls': 10000},
            'enterprise': {'datasets': 9999, 'storage_mb': 99999, 'api_calls': 99999},
        }
        return limits.get(self.plan, limits['free'])


class UserActivity(models.Model):
    """Track user activity for analytics and audit purposes."""

    class ActivityType(models.TextChoices):
        LOGIN = 'login', _('Login')
        LOGOUT = 'logout', _('Logout')
        UPLOAD = 'upload', _('Dataset Upload')
        ANALYSIS = 'analysis', _('Analysis Run')
        EXPORT = 'export', _('Export')
        API_CALL = 'api_call', _('API Call')

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='activities')
    activity_type = models.CharField(max_length=20, choices=ActivityType.choices)
    description = models.TextField(blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True)
    metadata = models.JSONField(default=dict, blank=True)  # Extra context
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _('User Activity')
        verbose_name_plural = _('User Activities')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'activity_type']),
            models.Index(fields=['created_at']),
        ]

    def __str__(self):
        return f"{self.user.email} - {self.activity_type} at {self.created_at}"
