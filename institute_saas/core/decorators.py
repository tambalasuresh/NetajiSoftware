from functools import wraps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect


def institute_required(allow_incomplete_onboarding=False):
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.institute or not request.membership:
                if request.user.is_platform_admin or request.user.is_superuser:
                    return redirect('platform_dashboard')
                messages.info(request, 'Please register an institute or ask your owner for an invite.')
                return redirect('register_institute')
            if not allow_incomplete_onboarding and not request.institute.onboarding_completed:
                return redirect('onboarding_needs')
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


def subscription_required(view_func):
    @institute_required()
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        sub = request.subscription
        if not sub or not sub.is_valid():
            messages.warning(
                request,
                'Your monthly subscription or trial has expired. Please renew your plan to continue using your workspace.',
            )
            return redirect('billing_overview')
        return view_func(request, *args, **kwargs)
    return _wrapped


def module_required(module_key):
    def decorator(view_func):
        @subscription_required
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if module_key not in request.enabled_module_keys:
                messages.info(
                    request,
                    f'The "{module_key}" module is currently turned off for your institute. Enable it below to use it.',
                )
                return redirect(f'/app/needs/?highlight={module_key}')
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


def role_required(*allowed_roles):
    def decorator(view_func):
        @institute_required()
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if request.membership.role not in allowed_roles:
                messages.error(request, 'You do not have permission to perform that action.')
                return redirect('workspace_dashboard')
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


def platform_admin_required(view_func):
    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not (request.user.is_platform_admin or request.user.is_superuser):
            messages.error(request, 'Platform administrator access required.')
            return redirect('workspace_dashboard')
        return view_func(request, *args, **kwargs)
    return _wrapped
