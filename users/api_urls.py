"""Users API URL Configuration"""

from django.urls import path
from rest_framework.authtoken.views import obtain_auth_token
from . import api_views

urlpatterns = [
    path('token/', obtain_auth_token, name='api-token'),
    path('me/', api_views.CurrentUserView.as_view(), name='api-me'),
    path('me/activities/', api_views.UserActivityView.as_view(), name='api-activities'),
]
