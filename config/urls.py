"""
SaaS Analytics Dashboard - Root URL Configuration
"""

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import RedirectView

urlpatterns = [
    # Admin
    path('admin/', admin.site.urls),

    # Redirect root to dashboard
    path('', RedirectView.as_view(url='/dashboard/', permanent=False)),

    # App URLs
    path('auth/', include('users.urls', namespace='users')),
    path('dashboard/', include('dashboard.urls', namespace='dashboard')),
    path('datasets/', include('datasets.urls', namespace='datasets')),
    path('analytics/', include('analytics.urls', namespace='analytics')),
    path('insights/', include('insights.urls', namespace='insights')),

    # REST API
    path('api/v1/', include('config.api_urls', namespace='api')),
]

# Serve media files in development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)

# Custom admin site branding
admin.site.site_header = 'SaaS Analytics Admin'
admin.site.site_title = 'Analytics Admin Portal'
admin.site.index_title = 'Analytics Dashboard Administration'
