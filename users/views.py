"""
Users App - Views
Class-based views for authentication, registration, and profile management.
"""

from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import (
    CreateView, UpdateView, DetailView, FormView, View, TemplateView
)
from django.utils import timezone

from .models import User, UserActivity
from .forms import (
    UserRegistrationForm, UserLoginForm,
    UserProfileForm, PasswordChangeForm
)


class RegisterView(CreateView):
    """Handle new user registration."""
    model = User
    form_class = UserRegistrationForm
    template_name = 'users/register.html'
    success_url = reverse_lazy('dashboard:overview')

    def dispatch(self, request, *args, **kwargs):
        # Redirect already authenticated users
        if request.user.is_authenticated:
            return redirect('dashboard:overview')
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        user = form.save()
        login(self.request, user)

        # Log registration activity
        UserActivity.objects.create(
            user=user,
            activity_type=UserActivity.ActivityType.LOGIN,
            description='User registered and logged in',
            ip_address=self._get_client_ip(),
        )

        messages.success(
            self.request,
            f'Welcome, {user.first_name}! Your account has been created. '
            f'Start by uploading your first dataset.'
        )
        return super().form_valid(form)

    def _get_client_ip(self):
        x_forwarded_for = self.request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            return x_forwarded_for.split(',')[0]
        return self.request.META.get('REMOTE_ADDR')


class LoginView(FormView):
    """Handle user login with activity logging."""
    form_class = UserLoginForm
    template_name = 'users/login.html'
    success_url = reverse_lazy('dashboard:overview')

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('dashboard:overview')
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        email = form.cleaned_data['email']
        password = form.cleaned_data['password']
        remember_me = form.cleaned_data.get('remember_me', False)

        user = authenticate(self.request, username=email, password=password)

        if user is not None:
            login(self.request, user)

            # Set session expiry based on "remember me"
            if not remember_me:
                self.request.session.set_expiry(0)  # Session cookie

            # Update last active timestamp
            user.last_active = timezone.now()
            user.save(update_fields=['last_active'])

            # Log login activity
            UserActivity.objects.create(
                user=user,
                activity_type=UserActivity.ActivityType.LOGIN,
                description='User logged in',
                ip_address=self.request.META.get('REMOTE_ADDR'),
                user_agent=self.request.META.get('HTTP_USER_AGENT', '')[:500],
            )

            messages.success(self.request, f'Welcome back, {user.first_name}!')

            # Redirect to "next" URL if provided
            next_url = self.request.GET.get('next', self.success_url)
            return redirect(next_url)
        else:
            form.add_error(None, 'Invalid email or password.')
            return self.form_invalid(form)


class LogoutView(LoginRequiredMixin, View):
    """Handle user logout."""

    def post(self, request):
        UserActivity.objects.create(
            user=request.user,
            activity_type=UserActivity.ActivityType.LOGOUT,
            description='User logged out',
        )
        logout(request)
        messages.info(request, 'You have been logged out successfully.')
        return redirect('users:login')


class ProfileView(LoginRequiredMixin, DetailView):
    """Display user profile page."""
    model = User
    template_name = 'users/profile.html'
    context_object_name = 'profile_user'

    def get_object(self):
        return self.request.user

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user

        # Recent activities
        context['recent_activities'] = UserActivity.objects.filter(
            user=user
        ).order_by('-created_at')[:10]

        # Usage stats
        context['usage_stats'] = {
            'datasets_count': user.datasets_count,
            'datasets_quota': user.datasets_quota,
            'storage_used_mb': round(user.storage_used_mb, 2),
            'plan_limits': user.get_plan_limits(),
        }

        return context


class ProfileEditView(LoginRequiredMixin, UpdateView):
    """Edit user profile."""
    model = User
    form_class = UserProfileForm
    template_name = 'users/profile_edit.html'
    success_url = reverse_lazy('users:profile')

    def get_object(self):
        return self.request.user

    def form_valid(self, form):
        messages.success(self.request, 'Profile updated successfully.')
        return super().form_valid(form)


class ChangePasswordView(LoginRequiredMixin, FormView):
    """Handle password change."""
    form_class = PasswordChangeForm
    template_name = 'users/change_password.html'
    success_url = reverse_lazy('users:profile')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        form.save()
        messages.success(self.request, 'Password changed successfully. Please log in again.')
        logout(self.request)
        return redirect('users:login')
