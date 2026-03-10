"""Users App - REST API Views"""

from rest_framework import generics, permissions
from .models import User, UserActivity
from .serializers import UserSerializer, UserActivitySerializer


class CurrentUserView(generics.RetrieveUpdateAPIView):
    """Get and update the current authenticated user."""
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user


class UserActivityView(generics.ListAPIView):
    """List user activities."""
    serializer_class = UserActivitySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return UserActivity.objects.filter(
            user=self.request.user
        ).order_by('-created_at')[:50]
