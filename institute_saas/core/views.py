from datetime import timedelta
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from billing.models import InstituteSubscription, ModuleCatalog, SubscriptionPlan
from billing.services import (
    CUSTOM_NEED_TEMPLATES,
    create_custom_need_from_template,
    ensure_catalog_seeded,
    sync_institute_modules,
)
from core.decorators import institute_required, role_required
from core.forms import InstituteRegistrationForm, SaaSLoginForm, TeamMemberInviteForm
from core.models import Institute, InstituteMembership, User
from workspace.models import CustomNeed


def _unique_username_from_email(email):
    base = email.split('@')[0][:25] or 'user'
    candidate = base
    counter = 1
    while User.objects.filter(username__iexact=candidate).exists():
        counter += 1
        candidate = f'{base}{counter}'
    return candidate


def landing(request):
    plans, modules = ensure_catalog_seeded()
    return render(
        request,
        'core/landing.html',
        {
            'plans': plans,
            'modules': modules,
            'templates_catalog': CUSTOM_NEED_TEMPLATES,
        },
    )


@transaction.atomic
def register_institute(request):
    if request.user.is_authenticated and request.institute:
        return redirect('workspace_dashboard')

    plans, _ = ensure_catalog_seeded()
    initial_plan = request.GET.get('plan') or 'growth'
    if request.method == 'POST':
        form = InstituteRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            cd = form.cleaned_data
            plan_slug = cd.get('plan_slug') or initial_plan
            plan = SubscriptionPlan.objects.filter(slug=plan_slug, is_active=True).first() or plans[0]

            parts = cd['owner_name'].strip().split(None, 1)
            first_name = parts[0]
            last_name = parts[1] if len(parts) > 1 else ''

            user = User.objects.create_user(
                username=_unique_username_from_email(cd['email']),
                email=cd['email'],
                password=cd['password'],
                first_name=first_name,
                last_name=last_name,
                phone=cd['phone'],
            )
            institute = Institute.objects.create(
                name=cd['institute_name'].strip(),
                institute_type=cd['institute_type'],
                owner=user,
                email=cd['email'],
                phone=cd['phone'],
                city=cd['city'].strip(),
                logo=cd.get('logo'),
                onboarding_completed=False,
            )
            InstituteMembership.objects.create(
                institute=institute,
                user=user,
                role='owner',
            )
            InstituteSubscription.objects.create(
                institute=institute,
                plan=plan,
                status='trial',
                trial_ends_at=timezone.now() + timedelta(days=plan.trial_days),
            )
            sync_institute_modules(institute, plan.included_keys())

            login(request, user, backend='core.backends.EmailOrUsernameBackend')
            request.session['active_institute_id'] = institute.id
            messages.success(
                request,
                f'Welcome! {institute.name} ({institute.code}) is registered. Now choose the modules & needs your institute requires.',
            )
            return redirect('onboarding_needs')
    else:
        form = InstituteRegistrationForm(initial={'plan_slug': initial_plan})

    return render(
        request,
        'core/register.html',
        {
            'form': form,
            'plans': plans,
            'selected_plan_slug': request.POST.get('plan_slug', initial_plan),
        },
    )


def login_view(request):
    if request.user.is_authenticated:
        if request.user.is_platform_admin or request.user.is_superuser:
            return redirect('platform_dashboard')
        if request.institute:
            return redirect('workspace_dashboard')

    form = SaaSLoginForm(request=request, data=request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.user_cache
        login(request, user)
        if user.is_platform_admin or user.is_superuser:
            messages.success(request, f'Welcome back, {user.get_full_name() or user.username}! Signed in to Platform Console.')
            return redirect('platform_dashboard')
        membership = (
            InstituteMembership.objects.select_related('institute')
            .filter(user=user, is_active=True, institute__is_active=True)
            .first()
        )
        if not membership:
            messages.warning(request, 'No active institute workspace found for your account.')
            return redirect('register_institute')
        request.session['active_institute_id'] = membership.institute_id
        messages.success(request, f'Welcome back, {user.get_full_name() or user.username}! Signed in to {membership.institute.name}.')
        if not membership.institute.onboarding_completed:
            return redirect('onboarding_needs')
        return redirect('workspace_dashboard')

    return render(request, 'core/login.html', {'form': form})


def logout_view(request):
    logout(request)
    messages.info(request, 'You have been signed out.')
    return redirect('landing')


@institute_required(allow_incomplete_onboarding=True)
def onboarding_needs(request):
    ensure_catalog_seeded()
    institute = request.institute
    sub = request.subscription
    modules = list(ModuleCatalog.objects.filter(is_active=True).order_by('display_order'))
    plans = list(SubscriptionPlan.objects.filter(is_active=True).order_by('display_order'))

    if request.method == 'POST':
        selected_plan_slug = request.POST.get('plan_slug')
        if selected_plan_slug:
            chosen_plan = SubscriptionPlan.objects.filter(slug=selected_plan_slug, is_active=True).first()
            if chosen_plan and sub:
                sub.plan = chosen_plan
                sub.save(update_fields=['plan', 'updated_at'])

        selected_modules = request.POST.getlist('modules')
        # Keep core modules if none selected so workspace always remains usable
        if not selected_modules:
            selected_modules = ['courses', 'students', 'fees', 'custom_needs']
        sync_institute_modules(institute, selected_modules)

        # Create any selected preset custom needs
        for tpl_key in request.POST.getlist('custom_templates'):
            create_custom_need_from_template(institute, tpl_key)

        # Optional custom need created inline during onboarding
        custom_name = (request.POST.get('custom_need_name') or '').strip()
        if custom_name:
            fields_raw = (request.POST.get('custom_need_fields') or '').strip()
            schema = []
            for idx, col in enumerate([c.strip() for c in fields_raw.split(',') if c.strip()][:6]):
                key = ''.join(ch.lower() if ch.isalnum() else '_' for ch in col).strip('_') or f'field_{idx+1}'
                schema.append({'key': key, 'label': col, 'type': 'text'})
            need, _ = CustomNeed.objects.get_or_create(
                institute=institute,
                name=custom_name,
                defaults={
                    'category': request.POST.get('custom_need_category') or 'other',
                    'description': (request.POST.get('custom_need_desc') or '').strip(),
                    'field_schema': schema or [{'key': 'details', 'label': 'Details', 'type': 'text'}],
                    'pin_to_top': True,
                },
            )
            need.get_subfields()
            # Ensure custom_needs module is turned on if user created a custom need
            if 'custom_needs' not in selected_modules:
                selected_modules.append('custom_needs')
                sync_institute_modules(institute, selected_modules)

        institute.onboarding_completed = True
        institute.save(update_fields=['onboarding_completed'])
        return redirect('onboarding_activate')

    enabled_keys = set(
        institute.module_configs.filter(is_enabled=True).values_list('module__key', flat=True)
    )
    existing_custom = list(institute.custom_needs.values_list('name', flat=True))
    return render(
        request,
        'core/onboarding_needs.html',
        {
            'modules': modules,
            'plans': plans,
            'enabled_keys': enabled_keys,
            'templates_catalog': CUSTOM_NEED_TEMPLATES,
            'existing_custom': existing_custom,
        },
    )


@institute_required(allow_incomplete_onboarding=True)
def onboarding_activate(request):
    institute = request.institute
    sub = request.subscription
    if not institute.onboarding_completed:
        institute.onboarding_completed = True
        institute.save(update_fields=['onboarding_completed'])

    breakdown = sub.calculate_monthly_breakdown()
    enabled_modules = list(
        institute.module_configs.select_related('module').filter(is_enabled=True)
    )
    custom_needs = list(institute.custom_needs.filter(is_active=True))

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'start_trial':
            messages.success(
                request,
                f'Your 14-day free trial for {institute.name} is active! Start adding courses, students, and custom needs.',
            )
            return redirect('workspace_dashboard')
        elif action == 'pay_now':
            return redirect('billing_checkout')

    return render(
        request,
        'core/onboarding_activate.html',
        {
            'breakdown': breakdown,
            'enabled_modules': enabled_modules,
            'custom_needs': custom_needs,
        },
    )


@login_required
def switch_institute(request, institute_id):
    membership = get_object_or_404(
        InstituteMembership,
        user=request.user,
        institute_id=institute_id,
        is_active=True,
        institute__is_active=True,
    )
    request.session['active_institute_id'] = membership.institute_id
    messages.success(request, f'Switched workspace to {membership.institute.name}.')
    return redirect('workspace_dashboard')


@role_required('owner', 'admin')
def team_list(request):
    institute = request.institute
    members = InstituteMembership.objects.select_related('user').filter(institute=institute)
    if request.method == 'POST':
        form = TeamMemberInviteForm(request.POST)
        if form.is_valid():
            cd = form.cleaned_data
            email = cd['email'].strip().lower()
            user = User.objects.filter(email__iexact=email).first()
            if not user:
                if not cd['password']:
                    form.add_error('password', 'Password is required when creating a new team member.')
                else:
                    parts = cd['full_name'].strip().split(None, 1)
                    user = User.objects.create_user(
                        username=_unique_username_from_email(email),
                        email=email,
                        password=cd['password'],
                        first_name=parts[0],
                        last_name=parts[1] if len(parts) > 1 else '',
                        phone=cd.get('phone', ''),
                    )
            if user and not form.errors:
                membership, created = InstituteMembership.objects.update_or_create(
                    institute=institute,
                    user=user,
                    defaults={'role': cd['role'], 'is_active': True},
                )
                msg = 'added' if created else 'updated'
                messages.success(request, f'{user.get_full_name() or user.email} {msg} as {membership.get_role_display()}.')
                return redirect('team_list')
    else:
        form = TeamMemberInviteForm()

    return render(request, 'core/team.html', {'members': members, 'form': form})


@role_required('owner', 'admin')
def team_toggle(request, membership_id):
    member = get_object_or_404(InstituteMembership, pk=membership_id, institute=request.institute)
    if member.role == 'owner':
        messages.error(request, 'Institute owner cannot be deactivated.')
    else:
        member.is_active = not member.is_active
        member.save(update_fields=['is_active'])
        messages.success(request, f'Updated status for {member.user.email}.')
    return redirect('team_list')
